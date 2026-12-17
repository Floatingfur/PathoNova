/*
 * PathoNova 2.2 — 浏览器本机病理切片识别引擎（ES module）
 * ---------------------------------------------------------------------------
 * 把本地研究版的 StudyEngine（micro / router）原样移植到浏览器：
 *   - 6 个 224 视图（全图、水平翻转、4 个 60% 局部窗）
 *   - Lunit ViT-Small + DINOv2-Small 两个 ONNX 编码器（ONNX Runtime Web, WASM）
 *   - 每个编码器 pool = [norm(前2视图均值) | norm(后4视图均值)]，拼接 3072 维
 *   - combine（去中心化 + 分块归一 + gain + 整体归一）
 *   - ranking（样本记忆近邻 + 线性分类 + 文本锚点融合，mix=[0.18,0.6]）
 *   - router 自动分型（gross/micro）与 overview 组织裁剪加权
 *
 * 图片解码、缩放、预处理、推理、排序全部在本机浏览器完成；除加载本站静态
 * 模型文件外不会发起任何网络请求。本模块只返回模型 id / 分数 / 警告，不提供
 * 中文病名（由页面用 book 数据补充）。分数是排序分，不是校准概率，也不能用于
 * 临床诊断。
 *
 * 用法：
 *   import { SliceEngine } from './assets/js/engine.js';
 *   const engine = new SliceEngine();
 *   await engine.load((p) => console.log(p.percent, p.message));
 *   const r = await engine.predict(fileOrBlobOrUrl, { mode: 'micro' });
 *   // r = { kind, top: [{id, name, score, groups}], note, weak, elapsed, ... }
 *
 * 说明：
 *   - mode: 'auto' | 'micro' | 'overview' | 'gross'（'gross' 在大体模型未内置时
 *     返回 unsupported:true 与空 top；auto 路由到大体时同样如此）
 *   - predict 支持 { signal }（AbortSignal）取消排队/下载/等待；正在进行的 WASM
 *     计算是单线程同步的，无法在计算中途打断。
 *   - 多次 predict 会按调用顺序串行执行（不会并发跑同一 session）。
 */

const ENGINE_VERSION = '2.2.0-web.1';

const DEFAULT_MODEL_BASE = new URL('../../models/', import.meta.url);
const DEFAULT_ORT_BASE = new URL('../vendor/ort/', import.meta.url);

const IMG = 224;
const PLANE = IMG * IMG;
const DIM = 768;
const EMBED = 3072;
const MAX_VIEW_SIDE = 2400;
const THUMB_SIDE = 1700;
const PIXEL_SIDE = 160;
/* 超过此像素数的大图先经 canvas 预览压到 4800 长边再读 RGB（避免一次性 RGBA 缓冲过大）。 */
const MAX_RASTER_PIXELS = 36000000;
const VIEW_WINDOW = 0.6;
/* study_vision.views: [ (y=0,x=0), (y=0,x=.4), (y=.4,x=0), (y=.4,x=.4) ] */
const PATCH_OFFSETS = [[0, 0], [0.4, 0], [0, 0.4], [0.4, 0.4]];
const MEAN = [0.485, 0.456, 0.406];
const STD = [0.229, 0.224, 0.225];

const VALID_MODES = new Set(['auto', 'micro', 'overview', 'gross']);
const GROSS_UNSUPPORTED_NOTE =
  '本机网页演示未加载大体识别模型（原版 gross 依赖 DINOv2-base 343MB 与 DINOv2-large 1.21GB 双编码器，体积过大），无法给出大体候选。请改用切片模式，或使用桌面研究版的大体识别。';

/* ------------------------------------------------------------------------- */
/* 小工具                                                                     */
/* ------------------------------------------------------------------------- */

function abortError() {
  try {
    return new DOMException('已取消', 'AbortError');
  } catch {
    const e = new Error('已取消');
    e.name = 'AbortError';
    return e;
  }
}

function throwIfAborted(signal) {
  if (signal && signal.aborted) {
    const reason = signal.reason;
    if (reason instanceof Error) throw reason;
    throw abortError();
  }
}

function makeAbortChecker(signal) {
  return () => throwIfAborted(signal);
}

function roundScore(x) {
  return Math.round(x * 10000) / 10000;
}

function secondsSince(t0) {
  const ms = (typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0;
  return Math.round(ms) / 1000;
}

/** Python round(): round half to even (only used for crop / thumbnail boxes). */
function pyRound(x) {
  const f = Math.floor(x);
  const d = x - f;
  if (d > 0.5) return f + 1;
  if (d < 0.5) return f;
  return f % 2 === 0 ? f : f + 1;
}

function fitWithin(width, height, maxSide) {
  if (Math.max(width, height) <= maxSide) return [width, height];
  const r = maxSide / Math.max(width, height);
  return [Math.max(1, pyRound(width * r)), Math.max(1, pyRound(height * r))];
}

function makeUrlList(base) {
  // 允许 modelBase / ortBase 传字符串或 URL，统一成带尾斜杠的绝对 URL。
  const u = base instanceof URL ? new URL(base.href) : new URL(String(base), import.meta.url);
  if (!u.pathname.endsWith('/')) u.pathname += '/';
  return u;
}

function createCanvas(w, h) {
  if (typeof document !== 'undefined' && document.createElement) {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }
  if (typeof OffscreenCanvas !== 'undefined') return new OffscreenCanvas(w, h);
  throw new Error('当前环境不支持 Canvas，无法在浏览器中预处理图片');
}

function ctx2d(canvas) {
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) throw new Error('无法创建 2D 绘图上下文');
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  return ctx;
}

function fmtBytes(n) {
  if (n >= 1 << 20) return (n / (1 << 20)).toFixed(n >= 10 * (1 << 20) ? 0 : 1) + ' MB';
  if (n >= 1024) return Math.round(n / 1024) + ' KB';
  return String(n) + ' B';
}

/* ------------------------------------------------------------------------- */
/* 图片解码                                                                   */
/* ------------------------------------------------------------------------- */

/**
 * 把一个 File/Blob、URL、ImageBitmap、<img>、canvas 或 ArrayBuffer 解码为可绘制的
 * { source, width, height, release() }。EXIF 方向在解码时应用，等价于 PIL 的
 * ImageOps.exif_transpose。
 */
async function decodeDrawable(input, signal) {
  throwIfAborted(signal);

  let blob = null;
  if (typeof input === 'string' || (typeof URL !== 'undefined' && input instanceof URL)) {
    const href = String(input);
    let res;
    try {
      res = await fetch(href, { signal });
    } catch (e) {
      if (e && e.name === 'AbortError') throw e;
      throw new Error('无法读取图片地址：' + href);
    }
    if (!res.ok) throw new Error('无法读取图片地址：' + href + '（HTTP ' + res.status + '）');
    blob = await res.blob();
  } else if (typeof Blob !== 'undefined' && input instanceof Blob) {
    blob = input;
  } else if (typeof ImageBitmap !== 'undefined' && input instanceof ImageBitmap) {
    return { source: input, width: input.width, height: input.height, release() {} };
  } else if (typeof HTMLImageElement !== 'undefined' && input instanceof HTMLImageElement) {
    const w = input.naturalWidth || input.width;
    const h = input.naturalHeight || input.height;
    if (!w || !h) throw new Error('图片尚未加载完成');
    return { source: input, width: w, height: h, release() {} };
  } else if ((typeof HTMLCanvasElement !== 'undefined' && input instanceof HTMLCanvasElement)
          || (typeof OffscreenCanvas !== 'undefined' && input instanceof OffscreenCanvas)) {
    return { source: input, width: input.width, height: input.height, release() {} };
  } else if (input instanceof ArrayBuffer) {
    blob = new Blob([input]);
  } else if (ArrayBuffer.isView(input)) {
    blob = new Blob([input.buffer.slice(input.byteOffset, input.byteOffset + input.byteLength)]);
  } else {
    throw new TypeError('不支持的图片输入：请传入 File / Blob / URL / ImageBitmap / HTMLImageElement');
  }

  throwIfAborted(signal);
  if (typeof createImageBitmap === 'function') {
    try {
      const bmp = await createImageBitmap(blob, { imageOrientation: 'from-image' });
      return {
        source: bmp, width: bmp.width, height: bmp.height,
        release() { try { bmp.close && bmp.close(); } catch { /* ignore */ } }
      };
    } catch (firstError) {
      try {
        const bmp = await createImageBitmap(blob);
        return {
          source: bmp, width: bmp.width, height: bmp.height,
          release() { try { bmp.close && bmp.close(); } catch { /* ignore */ } }
        };
      } catch { /* try <img> below */ }
    }
  }
  if (typeof Image === 'undefined' || typeof URL === 'undefined' || !URL.createObjectURL) {
    throw new Error('图片无法解码：当前浏览器不支持该图片格式');
  }
  const url = URL.createObjectURL(blob);
  try {
    const img = new Image();
    img.decoding = 'async';
    img.src = url;
    if (typeof img.decode === 'function') await img.decode();
    else await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = () => reject(new Error('decode failed'));
    });
    if (!img.naturalWidth || !img.naturalHeight) throw new Error('decode failed');
    return {
      source: img, width: img.naturalWidth, height: img.naturalHeight,
      release() { try { URL.revokeObjectURL(url); } catch { /* ignore */ } }
    };
  } catch (e) {
    try { URL.revokeObjectURL(url); } catch { /* ignore */ }
    throw new Error('图片无法解码：请换一张清晰的 JPEG / PNG / WebP 图片（TIFF / 数字全切片请先导出为普通图片）');
  }
}

/* ------------------------------------------------------------------------- */
/* 预处理：与原版 study_vision / study_engine 对齐                            */
/* ------------------------------------------------------------------------- */

/**
 * 把可绘制对象整幅画到 canvas 并取出 RGB 像素（Uint8Array, 3 字节/像素）。
 * 原版由 PIL 解码；浏览器解码器的 JPEG 舍入可能相差 ±1 个灰阶，无法完全一致。
 */
function readRasterRGB(source, width, height) {
  const canvas = createCanvas(width, height);
  const ctx = ctx2d(canvas);
  ctx.drawImage(source, 0, 0, width, height, 0, 0, width, height);
  const data = ctx.getImageData(0, 0, width, height).data;
  canvas.width = 0;
  const rgb = new Uint8Array(width * height * 3);
  for (let i = 0, j = 0; i < data.length; i += 4, j += 3) {
    rgb[j] = data[i];
    rgb[j + 1] = data[i + 1];
    rgb[j + 2] = data[i + 2];
  }
  return rgb;
}

/* ---- Pillow (10.4) src/libImaging/Resample.c 的 8bpc 可分离重采样移植 ----
 * 原版 study_vision.views 用 Image.BICUBIC 把裁剪/整图缩到 224；长边 > 2400 时
 * 先 thumbnail(LANCZOS)。直接用 canvas.drawImage 的浏览器滤波器与 PIL 的
 * 抗锯齿 support 不同，会让嵌入偏移约 0.01–0.02；这里按 PIL 的核、support
 * 缩放、22-bit 定点系数和两遍（先横后纵）卷积逐项复刻，使预处理与 PIL 对齐。
 */
const PIL_PRECISION_BITS = 22;
const PIL_PRECISION_SCALE = 1 << PIL_PRECISION_BITS;   // 4194304
const PIL_HALF = 1 << (PIL_PRECISION_BITS - 1);          // 2097152

function pilKernel(kind, x) {
  if (kind === 'lanczos') {
    if (x < 0) x = -x;
    if (x === 0) return 1;
    if (x >= 3) return 0;
    const px = x * Math.PI;
    const s1 = Math.sin(px) / px;
    const q = px / 3;
    return s1 * (Math.sin(q) / q);
  }
  // bicubic, a = -0.5 (Pillow Resample.c)
  const a = -0.5;
  if (x < 0) x = -x;
  if (x < 1.0) return ((a + 2.0) * x - (a + 3.0)) * x * x + 1;
  if (x < 2.0) return (((x - 5) * x + 8) * x - 4) * a;
  return 0;
}

function pilPrecomputeCoeffs(inSize, in0, in1, outSize, kind) {
  const supportBase = kind === 'lanczos' ? 3.0 : 2.0;
  const scale = (in1 - in0) / outSize;
  let filterscale = scale;
  if (filterscale < 1.0) filterscale = 1.0;
  const support = supportBase * filterscale;
  const ksize = Math.ceil(support) * 2 + 1;
  const bounds = new Int32Array(outSize * 2);
  const coeffs = new Int32Array(outSize * ksize);
  const k = new Float64Array(ksize);
  const ss = 1.0 / filterscale;
  for (let xx = 0; xx < outSize; xx++) {
    const center = in0 + (xx + 0.5) * scale;
    let xmin = Math.trunc(center - support + 0.5);
    if (xmin < 0) xmin = 0;
    let xmax = Math.trunc(center + support + 0.5);
    if (xmax > inSize) xmax = inSize;
    xmax -= xmin;
    let ww = 0;
    for (let x = 0; x < xmax; x++) {
      const w = pilKernel(kind, (x + xmin - center + 0.5) * ss);
      k[x] = w;
      ww += w;
    }
    const base = xx * ksize;
    for (let x = 0; x < xmax; x++) {
      let v = k[x];
      if (ww !== 0) v /= ww;
      coeffs[base + x] = Math.trunc(v < 0 ? -0.5 + v * PIL_PRECISION_SCALE : 0.5 + v * PIL_PRECISION_SCALE);
    }
    for (let x = xmax; x < ksize; x++) coeffs[base + x] = 0;
    bounds[xx * 2] = xmin;
    bounds[xx * 2 + 1] = xmax;
  }
  return { bounds, coeffs, ksize };
}

function pilClip8(sum) {
  const v = Math.floor(sum / PIL_PRECISION_SCALE);
  return v < 0 ? 0 : (v > 255 ? 255 : v);
}

/**
 * 对 RGB 像素的矩形 (sx,sy,sw,sh) 做 PIL 风格 resize → (outW,outH)。
 * 与 Image.crop(box).resize((outW,outH), BICUBIC/LANCZOS) 等价。
 */
function pilResample(rgb, width, height, sx, sy, sw, sh, outW, outH, kind) {
  // 关键：系数必须在“先 crop 再 resize”的局部坐标系里计算（in0=0，in1=sw/sh）。
  // Pillow 对负下标的 (int) 截断发生在 clamp 之前，若直接传 box 坐标，边缘会多取 1 个像素。
  const hc = pilPrecomputeCoeffs(sw, 0, sw, outW, kind);
  const vc = pilPrecomputeCoeffs(sh, 0, sh, outH, kind);
  const hb = hc.bounds, hk = hc.coeffs, hks = hc.ksize;
  const vb = vc.bounds, vk = vc.coeffs, vks = vc.ksize;
  // 横向 pass：只算纵向会用到的源行区间（比 PIL 的 ybox 裁剪略宽，结果相同）
  const tmp = new Uint8Array(outW * sh * 3);
  for (let yy = 0; yy < sh; yy++) {
    const rowOff = ((sy + yy) * width) * 3;
    const tmpRow = yy * outW * 3;
    for (let xx = 0; xx < outW; xx++) {
      const xmin = hb[xx * 2], xmax = hb[xx * 2 + 1];
      const kbase = xx * hks;
      let s0 = PIL_HALF, s1 = PIL_HALF, s2 = PIL_HALF;
      for (let x = 0; x < xmax; x++) {
        const k = hk[kbase + x];
        const i = rowOff + (sx + xmin + x) * 3;
        s0 += rgb[i] * k;
        s1 += rgb[i + 1] * k;
        s2 += rgb[i + 2] * k;
      }
      const o = tmpRow + xx * 3;
      tmp[o] = pilClip8(s0);
      tmp[o + 1] = pilClip8(s1);
      tmp[o + 2] = pilClip8(s2);
    }
  }
  // 纵向 pass
  const out = new Uint8Array(outW * outH * 3);
  for (let yy = 0; yy < outH; yy++) {
    const ymin = vb[yy * 2], ymax = vb[yy * 2 + 1];
    const kbase = yy * vks;
    const outRow = yy * outW * 3;
    for (let xx = 0; xx < outW; xx++) {
      let s0 = PIL_HALF, s1 = PIL_HALF, s2 = PIL_HALF;
      for (let y = 0; y < ymax; y++) {
        const k = vk[kbase + y];
        const i = ((ymin + y) * outW + xx) * 3;
        s0 += tmp[i] * k;
        s1 += tmp[i + 1] * k;
        s2 += tmp[i + 2] * k;
      }
      const o = outRow + xx * 3;
      out[o] = pilClip8(s0);
      out[o + 1] = pilClip8(s1);
      out[o + 2] = pilClip8(s2);
    }
  }
  return out;
}

/**
 * 读 160×160 的像素做质量门禁。
 * 原版：thumb=im.copy(); thumb.thumbnail((1700,1700))（默认 BICUBIC）；
 *       pixels=thumb.resize((160,160))（默认 BICUBIC）。
 * 输入/输出均为 RGB（3 字节/像素）。
 */
function readPixels160(rgb, width, height) {
  let work = rgb, w = width, h = height;
  if (Math.max(w, h) > THUMB_SIDE) {
    const [tw, th] = fitWithin(w, h, THUMB_SIDE);
    work = pilResample(rgb, width, height, 0, 0, width, height, tw, th, 'bicubic');
    w = tw;
    h = th;
  }
  return pilResample(work, w, h, 0, 0, w, h, PIXEL_SIDE, PIXEL_SIDE, 'bicubic');
}

/** 原版 StudyEngine.predict 的入口质量检查（对 160×160 RGB 像素）。 */
function assertUsablePixels(pixels, width, height) {
  const message = '图片过小、近空白或缺少可见组织。请换一张清晰的图。';
  if (Math.min(width, height) < 90) throw new Error(message);
  const n = PIXEL_SIDE * PIXEL_SIDE;
  let sum = 0, sum2 = 0, white = 0;
  for (let i = 0; i < n; i++) {
    const o = i * 3;
    const r = pixels[o], g = pixels[o + 1], b = pixels[o + 2];
    const m = (r + g + b) / 3;
    sum += m;
    sum2 += m * m;
    if (r > 244 && g > 244 && b > 244) white++;
  }
  const mean = sum / n;
  const variance = Math.max(0, sum2 / n - mean * mean);
  if (Math.sqrt(variance) < 4 || white / n > 0.988) throw new Error(message);
}

function writeView(out, view, rgb, flip) {
  const base = view * 3 * PLANE;
  const oR = base;
  const oG = base + PLANE;
  const oB = base + 2 * PLANE;
  for (let y = 0; y < IMG; y++) {
    const row = y * IMG;
    for (let x = 0; x < IMG; x++) {
      const i = (row + (flip ? IMG - 1 - x : x)) * 3;
      const j = row + x;
      out[oR + j] = (rgb[i] / 255 - MEAN[0]) / STD[0];
      out[oG + j] = (rgb[i + 1] / 255 - MEAN[1]) / STD[1];
      out[oB + j] = (rgb[i + 2] / 255 - MEAN[2]) / STD[2];
    }
  }
}

/**
 * study_vision.views(im, patches=None) 的浏览器实现（PIL 兼容重采样）。
 * @param {Uint8Array} rgb   整幅 RGB 像素
 * @param {number} width
 * @param {number} height
 * @param {number[]|null} [region]  可选 [x,y,w,h]（overview 的组织裁剪），用于嵌入裁剪区域
 * @returns {Float32Array} 6×3×224×224，布局与 inputs(arr,'lunit'|'dinov2') 相同
 */
function viewsFromRaster(rgb, width, height, region) {
  let rx = 0, ry = 0, rw = width, rh = height;
  if (region) {
    rx = region[0]; ry = region[1]; rw = region[2]; rh = region[3];
  }
  let work = rgb, ww = width, hh = height;
  if (Math.max(rw, rh) > MAX_VIEW_SIDE) {
    const [nw, nh] = fitWithin(rw, rh, MAX_VIEW_SIDE);
    work = pilResample(rgb, width, height, rx, ry, rw, rh, nw, nh, 'lanczos');
    ww = nw; hh = nh; rx = 0; ry = 0; rw = nw; rh = nh;
  }
  const out = new Float32Array(6 * 3 * PLANE);
  const glob = pilResample(work, ww, hh, rx, ry, rw, rh, IMG, IMG, 'bicubic');
  writeView(out, 0, glob, false);
  writeView(out, 1, glob, true);
  for (let i = 0; i < PATCH_OFFSETS.length; i++) {
    const fx = PATCH_OFFSETS[i][0], fy = PATCH_OFFSETS[i][1];
    const x0 = Math.trunc(rw * fx), y0 = Math.trunc(rh * fy);
    const x1 = Math.trunc(rw * (fx + VIEW_WINDOW)), y1 = Math.trunc(rh * (fy + VIEW_WINDOW));
    const patch = pilResample(work, ww, hh, rx + x0, ry + y0, x1 - x0, y1 - y0, IMG, IMG, 'bicubic');
    writeView(out, 2 + i, patch, false);
  }
  return out;
}

/** 测试/调试便捷入口：直接对可绘制对象做 views（内部自行取 RGB 像素）。 */
function viewsFromSource(source, width, height) {
  return viewsFromRaster(readRasterRGB(source, width, height), width, height, null);
}

/**
 * overview 模式的“额外组织裁剪”框（在 160×160 像素上计算）。
 * 返回 {x0,y0,x1,y1} 或 null；坐标是 160×160 像素网格单位，pixels 为 RGB。
 */
function overviewBox(pixels) {
  let count = 0, minX = PIXEL_SIDE, minY = PIXEL_SIDE, maxX = -1, maxY = -1;
  for (let y = 0; y < PIXEL_SIDE; y++) {
    for (let x = 0; x < PIXEL_SIDE; x++) {
      const i = (y * PIXEL_SIDE + x) * 3;
      const r = pixels[i], g = pixels[i + 1], b = pixels[i + 2];
      if (r - g > 9 && b - g > 3 && (r + g + b) / 3 < 236) {
        count++;
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (count <= 100) return null;
  const x0 = Math.max(0, minX - 3), y0 = Math.max(0, minY - 3);
  const x1 = Math.min(PIXEL_SIDE, maxX + 4), y1 = Math.min(PIXEL_SIDE, maxY + 4);
  if ((x1 - x0) * (y1 - y0) < 0.83 * PIXEL_SIDE * PIXEL_SIDE && Math.min(x1 - x0, y1 - y0) > 24) {
    return { x0, y0, x1, y1 };
  }
  return null;
}

/* ------------------------------------------------------------------------- */
/* 头文件解码（float16 → float32）                                             */
/* ------------------------------------------------------------------------- */

const F16_LUT = (() => {
  const lut = new Float32Array(65536);
  const f32 = new Float32Array(1);
  const u32 = new Uint32Array(f32.buffer);
  for (let h = 0; h < 65536; h++) {
    const s = (h & 0x8000) << 16;
    const e = (h >> 10) & 0x1f;
    const f = h & 0x3ff;
    if (e === 0) {
      if (f === 0) {
        u32[0] = s;
      } else {
        let m = f;
        let ee = 127 - 14 + 1;
        while ((m & 0x400) === 0) { m <<= 1; ee--; }
        m &= 0x3ff;
        u32[0] = s | (ee << 23) | (m << 13);
      }
    } else if (e === 31) {
      u32[0] = s | 0x7f800000 | (f << 13);
    } else {
      u32[0] = s | ((e + 112) << 23) | (f << 13);
    }
    lut[h] = f32[0];
  }
  return lut;
})();

function decodeArray(spec, buffer) {
  const count = spec.shape.reduce((a, b) => a * b, 1);
  if (spec.offset + count * (spec.dtype === 'float16' ? 2 : 4) > buffer.byteLength) {
    throw new Error('heads.bin 与 manifest.json 不一致（' + spec.dtype + ' 越界）');
  }
  if (spec.dtype === 'float32') return new Float32Array(buffer, spec.offset, count);
  if (spec.dtype === 'int32') return new Int32Array(buffer, spec.offset, count);
  if (spec.dtype === 'float16') {
    const src = new Uint16Array(buffer, spec.offset, count);
    const out = new Float32Array(count);
    for (let i = 0; i < count; i++) out[i] = F16_LUT[src[i]];
    return out;
  }
  throw new Error('未知的数组类型：' + spec.dtype);
}

function decodeHeads(manifest, buffer) {
  const heads = {};
  for (const [name, h] of Object.entries(manifest.heads)) {
    const arrays = {};
    for (const [key, spec] of Object.entries(h.arrays)) arrays[key] = decodeArray(spec, buffer);
    heads[name] = {
      ids: h.ids, names: h.names || h.ids, groups: h.groups, mix: h.mix,
      center: arrays.center, gain: arrays.gain, labels: arrays.labels,
      memory: arrays.memory, coefT: arrays.coefT, anchors: arrays.anchors,
    };
  }
  return heads;
}

/* ------------------------------------------------------------------------- */
/* 纯数学：combine / pool / ranking（与原版逐行对应）                          */
/* ------------------------------------------------------------------------- */

function poolZ(z) {
  // z: Float32Array(6*768) → Float32Array(1536) = norm(mean(z[0:2])) | norm(mean(z[2:6]))
  const out = new Float32Array(2 * DIM);
  for (let part = 0; part < 2; part++) {
    const from = part === 0 ? 0 : 2;
    const to = part === 0 ? 2 : 6;
    const base = part * DIM;
    for (let d = 0; d < DIM; d++) {
      let s = 0;
      for (let r = from; r < to; r++) s += z[r * DIM + d];
      out[base + d] = s / (to - from);
    }
    let ss = 0;
    for (let d = 0; d < DIM; d++) ss += out[base + d] * out[base + d];
    const inv = 1 / Math.max(Math.sqrt(ss), 1e-7);
    for (let d = 0; d < DIM; d++) out[base + d] *= inv;
  }
  return out;
}

/** study_engine.combine(x, center, gain) 对单样本（1×3072）的实现。 */
function combineEmbedding(embed, center, gain) {
  const out = new Float32Array(EMBED);
  for (let c = 0; c < 4; c++) {
    const off = c * DIM;
    let ss = 0;
    for (let d = 0; d < DIM; d++) {
      const v = embed[off + d] - center[off + d];
      ss += v * v;
    }
    const inv = 1 / Math.max(Math.sqrt(ss), 1e-7);
    const g = gain ? gain[c] : 1;
    for (let d = 0; d < DIM; d++) out[off + d] = (embed[off + d] - center[off + d]) * inv * g;
  }
  let ss = 0;
  for (let d = 0; d < EMBED; d++) ss += out[d] * out[d];
  const inv = 1 / Math.max(Math.sqrt(ss), 1e-7);
  for (let d = 0; d < EMBED; d++) out[d] *= inv;
  return out;
}

/**
 * study_engine.ranking(data, x)（单样本）：
 *   near[i] = max_{labels[j]==i} xx·memory[j]
 *   visual  = xx·coef
 *   text    = norm(visual·anchors)·anchorsᵀ
 *   score   = (1-w)·norm(visual) + w·text + knn·near
 */
function rankHead(head, embed) {
  const C = head.ids.length;
  const N = head.labels.length;
  const A = head.anchors.length / C;
  const xx = combineEmbedding(embed, head.center, head.gain);

  const near = new Float32Array(C).fill(-Infinity);
  const memory = head.memory;
  for (let j = 0; j < N; j++) {
    const base = j * EMBED;
    let s = 0;
    for (let d = 0; d < EMBED; d++) s += xx[d] * memory[base + d];
    const lab = head.labels[j];
    if (s > near[lab]) near[lab] = s;
  }

  const visual = new Float32Array(C);
  const coefT = head.coefT;
  for (let c = 0; c < C; c++) {
    const base = c * EMBED;
    let s = 0;
    for (let d = 0; d < EMBED; d++) s += xx[d] * coefT[base + d];
    visual[c] = s;
  }

  const anchors = head.anchors;
  const tv = new Float32Array(A);
  for (let c = 0; c < C; c++) {
    const v = visual[c];
    const base = c * A;
    for (let d = 0; d < A; d++) tv[d] += v * anchors[base + d];
  }
  let ts = 0;
  for (let d = 0; d < A; d++) ts += tv[d] * tv[d];
  const tinv = 1 / Math.max(Math.sqrt(ts), 1e-7);
  for (let d = 0; d < A; d++) tv[d] *= tinv;
  const text = new Float32Array(C);
  for (let c = 0; c < C; c++) {
    const base = c * A;
    let s = 0;
    for (let d = 0; d < A; d++) s += tv[d] * anchors[base + d];
    text[c] = s;
  }

  let vs = 0;
  for (let c = 0; c < C; c++) vs += visual[c] * visual[c];
  const vnorm = Math.max(Math.sqrt(vs), 1e-6);
  const weight = head.mix[0], knn = head.mix[1];
  const scores = new Float32Array(C);
  for (let c = 0; c < C; c++) {
    scores[c] = (1 - weight) * (visual[c] / vnorm) + weight * text[c] + knn * near[c];
  }
  return { scores, near, combined: xx };
}

function topIndices(scores, k) {
  const idx = new Array(scores.length);
  for (let i = 0; i < scores.length; i++) idx[i] = i;
  idx.sort((a, b) => (scores[b] - scores[a]) || (a - b));
  return idx.slice(0, k);
}

/* ------------------------------------------------------------------------- */
/* 引擎                                                                       */
/* ------------------------------------------------------------------------- */

export class SliceEngine {
  /**
   * @param {{modelBase?: string|URL, ortBase?: string|URL, threads?: number}} [options]
   *   modelBase / ortBase 默认相对 engine.js 解析（../../models/ 与 ../vendor/ort/）。
   *   threads 默认 1（单线程 WASM，不依赖 COOP/COEP）。
   */
  constructor(options = {}) {
    this.version = ENGINE_VERSION;
    this.modelBase = makeUrlList(options.modelBase || DEFAULT_MODEL_BASE);
    this.ortBase = makeUrlList(options.ortBase || DEFAULT_ORT_BASE);
    this.threads = Number.isFinite(options.threads) && options.threads >= 1 ? Math.floor(options.threads) : 1;
    this._ready = false;
    this._loadPromise = null;
    this._loadListeners = new Set();
    this._ort = null;
    this._sessions = null;
    this._manifest = null;
    this._heads = null;
    this._tail = Promise.resolve();
    this.loadInfo = null;
  }

  /** 模型是否已加载完毕。 */
  get ready() { return this._ready; }

  /** 模型 manifest（加载完成后可用）。 */
  get manifest() { return this._manifest; }

  /** 触发一次进度回调；回调里的异常不会影响加载。 */
  _emitProgress(payload) {
    for (const fn of Array.from(this._loadListeners)) {
      try { fn(payload); } catch { /* 忽略页面回调错误 */ }
    }
  }

  /**
   * 加载 ONNX Runtime（本地 WASM 文件）、两个编码器与 heads.bin。
   * 多次调用复用同一个加载 Promise 与同一份会话。
   * @param {(p:{phase:string,percent:number,overall:number,loaded:number,total:number,file:string|null,message:string})=>void} [onProgress]
   * @returns {Promise<SliceEngine>}
   */
  load(onProgress) {
    if (typeof onProgress === 'function') this._loadListeners.add(onProgress);
    const detach = () => {
      if (typeof onProgress === 'function') this._loadListeners.delete(onProgress);
    };
    if (this._ready) {
      this._emitProgress({
        phase: 'ready', percent: 100, overall: 100, loaded: 1, total: 1, file: null, message: '模型已就绪'
      });
      detach();
      return Promise.resolve(this);
    }
    if (!this._loadPromise) {
      this._loadPromise = this._doLoad().catch((error) => {
        this._loadPromise = null;
        this._ready = false;
        try { this._releaseSessions(); } catch { /* ignore */ }
        throw error;
      });
    }
    return this._loadPromise.finally(detach);
  }

  async _doLoad() {
    const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
    const signal = null;
    this._emitProgress({ phase: 'download', percent: 0, overall: 0, loaded: 0, total: 0, file: 'manifest.json', message: '正在读取模型清单…' });

    const manifestUrl = new URL('manifest.json', this.modelBase).href;
    let manifest = null;
    try {
      const res = await fetch(manifestUrl, { signal });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      manifest = await res.json();
    } catch (e) {
      throw new Error('无法加载模型清单 manifest.json（' + (e && e.message ? e.message : e) + '）');
    }
    if (!manifest || manifest.format !== 'pathonova-browser-heads') {
      throw new Error('模型清单格式不匹配：' + manifestUrl);
    }
    if (!manifest.binary || !Array.isArray(manifest.encoders) || !manifest.heads || !manifest.heads.micro) {
      throw new Error('模型清单缺少必要的 heads/encoders 字段');
    }

    const totalBytes = manifest.binary.bytes + manifest.encoders.reduce((s, e) => s + Number(e.bytes || 0), 0);
    let completedBytes = 0;
    let lastPercent = -1;
    let lastEmit = 0;
    const emitDownload = (file, fileLoaded, fileTotal, force) => {
      const loaded = completedBytes + fileLoaded;
      const percent = Math.min(89, Math.floor((loaded / Math.max(totalBytes, 1)) * 90));
      const now = typeof performance !== 'undefined' ? performance.now() : Date.now();
      if (!force && percent === lastPercent && now - lastEmit < 150) return;
      lastPercent = percent;
      lastEmit = now;
      this._emitProgress({
        phase: 'download', percent, overall: percent, loaded, total: totalBytes,
        file, fileLoaded, fileTotal, message: '正在加载 ' + file + '（' + percent + '%）'
      });
    };

    const download = async (file, expectedBytes) => {
      const url = new URL(file, this.modelBase).href;
      let res;
      try {
        res = await fetch(url, { signal });
      } catch (e) {
        throw new Error('无法下载模型文件 ' + file + '（' + (e && e.message ? e.message : e) + '）');
      }
      if (!res.ok) throw new Error('无法下载模型文件 ' + file + '（HTTP ' + res.status + '）');
      const total = Number(expectedBytes) || Number(res.headers.get('content-length')) || 0;
      let bytes;
      if (res.body && typeof res.body.getReader === 'function') {
        const reader = res.body.getReader();
        const chunks = [];
        let received = 0;
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          if (!value) continue;
          chunks.push(value);
          received += value.byteLength;
          emitDownload(file, received, total || received, false);
        }
        bytes = new Uint8Array(received);
        let pos = 0;
        for (const c of chunks) { bytes.set(c, pos); pos += c.byteLength; }
        emitDownload(file, received, total || received, true);
      } else {
        bytes = new Uint8Array(await res.arrayBuffer());
        emitDownload(file, bytes.byteLength, bytes.byteLength, true);
      }
      completedBytes += bytes.byteLength;
      emitDownload(file, 0, 0, true);
      return bytes;
    };

    // 1) heads.bin + 两个编码器（顺序下载，便于进度展示与失败定位）
    const headsBytes = await download(manifest.binary.file || 'heads.bin', manifest.binary.bytes);
    const modelBytes = {};
    for (const enc of manifest.encoders) {
      modelBytes[enc.name] = await download(enc.file, enc.bytes);
    }
    const downloadsDone = typeof performance !== 'undefined' ? performance.now() : Date.now();

    // 2) 本地 ONNX Runtime（WASM only；不依赖 CDN）
    this._emitProgress({
      phase: 'init', percent: 90, overall: 90, loaded: totalBytes, total: totalBytes, file: null,
      message: '正在初始化本机推理运行时…'
    });
    let ort;
    try {
      ort = await import(new URL('ort.wasm.min.mjs', this.ortBase).href);
    } catch (e) {
      throw new Error('无法加载本地 ONNX Runtime（' + (e && e.message ? e.message : e) + '）');
    }
    if (!ort || !ort.env || !ort.env.wasm || typeof ort.InferenceSession === 'undefined') {
      throw new Error('本地 ONNX Runtime 模块格式不正确');
    }
    ort.env.wasm.wasmPaths = this.ortBase.href;
    ort.env.wasm.numThreads = this.threads;
    ort.env.wasm.simd = true;
    ort.env.wasm.proxy = false;
    try { ort.env.logLevel = 'warning'; } catch { /* ignore */ }
    this._ort = ort;
    if (this.threads > 1 && typeof crossOriginIsolated !== 'undefined' && !crossOriginIsolated) {
      // 浏览器会忽略无隔离环境的多线程；回退到单线程，避免只创建 worker 不工作。
      ort.env.wasm.numThreads = 1;
      this.threads = 1;
    }

    this._emitProgress({ phase: 'init', percent: 92, overall: 92, loaded: totalBytes, total: totalBytes, file: null, message: '正在初始化 Lunit 编码器…' });
    const sessions = {};
    try {
      sessions.lunit = await ort.InferenceSession.create(modelBytes.lunit, {
        executionProviders: ['wasm'], graphOptimizationLevel: 'all', executionMode: 'sequential'
      });
      this._emitProgress({ phase: 'init', percent: 96, overall: 96, loaded: totalBytes, total: totalBytes, file: null, message: '正在初始化 DINOv2 编码器…' });
      sessions.dinov2 = await ort.InferenceSession.create(modelBytes.dinov2, {
        executionProviders: ['wasm'], graphOptimizationLevel: 'all', executionMode: 'sequential'
      });
    } catch (e) {
      throw new Error('ONNX 编码器会话初始化失败（' + (e && e.message ? e.message : e) + '）');
    }

    // 3) heads.bin 解码（float16 → float32）
    let heads;
    try {
      heads = decodeHeads(manifest, headsBytes.buffer);
    } catch (e) {
      throw new Error('heads.bin 解码失败（' + (e && e.message ? e.message : e) + '）');
    }

    this._manifest = manifest;
    this._heads = heads;
    this._sessions = sessions;
    this._ready = true;
    const end = typeof performance !== 'undefined' ? performance.now() : Date.now();
    this.loadInfo = {
      totalBytes,
      downloadMs: Math.round(downloadsDone - t0),
      initMs: Math.round(end - downloadsDone),
      loadMs: Math.round(end - t0)
    };
    this._emitProgress({
      phase: 'ready', percent: 100, overall: 100, loaded: totalBytes, total: totalBytes, file: null,
      message: '模型已就绪（' + fmtBytes(totalBytes) + '）'
    });
    return this;
  }

  _releaseSessions() {
    if (this._sessions) {
      for (const s of Object.values(this._sessions)) {
        try { if (s && typeof s.release === 'function') s.release(); } catch { /* ignore */ }
      }
    }
    this._sessions = null;
    this._heads = null;
    this._ready = false;
  }

  /** 释放会话（之后可重新 load）。 */
  async dispose() {
    this._releaseSessions();
    this._loadPromise = null;
    this.loadInfo = null;
  }

  /**
   * 对一张图片做本机识别。
   * @param {File|Blob|string|URL|ImageBitmap|HTMLImageElement|HTMLCanvasElement|ArrayBuffer} input
   * @param {{mode?: 'auto'|'micro'|'overview'|'gross', site?: string, signal?: AbortSignal}} [opts]
   * @returns {Promise<object>} 结果：{kind, top:[{id,name,score,groups}], note, weak, elapsed, ...}
   */
  async predict(input, opts = {}) {
    const options = opts || {};
    const signal = options.signal;
    throwIfAborted(signal);
    if (!this._ready) await this.load(options.onProgress);
    throwIfAborted(signal);
    const run = () => this._predict(input, options);
    const p = this._tail.then(run, run);
    this._tail = p.catch(() => {});
    return p;
  }

  async _runEncoder(name, views, signal) {
    throwIfAborted(signal);
    const ort = this._ort;
    if (!ort) throw new Error('引擎尚未加载');
    const session = this._sessions[name];
    const input = new ort.Tensor('float32', views, [6, 3, IMG, IMG]);
    const out = await session.run({ x: input });
    const z = out && out.z && out.z.data;
    if (!z || z.length !== 6 * DIM) throw new Error('编码器输出维度异常：' + name);
    return poolZ(z);
  }

  /** 6 视图 → 3072 维嵌入（lunit 1536 在前，dinov2 1536 在后；对应原版 session 顺序）。 */
  async _embedViews(views, signal) {
    const lunit = await this._runEncoder('lunit', views, signal);
    const dinov2 = await this._runEncoder('dinov2', views, signal);
    throwIfAborted(signal);
    const embed = new Float32Array(EMBED);
    embed.set(lunit, 0);
    embed.set(dinov2, 1536);
    return embed;
  }

  async _predict(input, opts) {
    const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
    const mode = opts.mode || 'micro';
    if (!VALID_MODES.has(mode)) throw new Error('不支持的模式');
    const signal = opts.signal;
    throwIfAborted(signal);

    const drawable = await decodeDrawable(input, signal);
    try {
      const { source } = drawable;
      throwIfAborted(signal);

      // 极大图先经 canvas 预览压到 4800 长边（正常照片不会触发），再取 RGB 像素。
      let rasterSource = source;
      let width = drawable.width, height = drawable.height;
      let tempCanvas = null;
      if (width * height > MAX_RASTER_PIXELS) {
        const fit = fitWithin(width, height, 4800);
        tempCanvas = createCanvas(fit[0], fit[1]);
        ctx2d(tempCanvas).drawImage(source, 0, 0, width, height, 0, 0, fit[0], fit[1]);
        rasterSource = tempCanvas;
        width = fit[0];
        height = fit[1];
      }
      const rgb = readRasterRGB(rasterSource, width, height);
      if (tempCanvas) tempCanvas.width = 0;
      throwIfAborted(signal);

      // ---- 原版入口质量门禁（在 160×160 像素上） ----
      const pixel160 = readPixels160(rgb, width, height);
      assertUsablePixels(pixel160, drawable.width, drawable.height);
      throwIfAborted(signal);

      if (mode === 'gross') {
        return {
          kind: 'gross', mode, site: '', match: null, top: [], note: GROSS_UNSUPPORTED_NOTE, weak: true,
          elapsed: secondsSince(t0), tiles: 0, preview: null, unsupported: true, route: null,
          engine: ENGINE_VERSION
        };
      }

      // ---- views + 嵌入 ----
      const views = viewsFromRaster(rgb, width, height, null);
      let embed = await this._embedViews(views, signal);
      throwIfAborted(signal);

      // ---- router（与原版一致：用未做 overview 混合的嵌入） ----
      const routerHead = this._heads.router;
      const routeRes = rankHead(routerHead, embed);
      const routeOrder = topIndices(routeRes.scores, 2);
      const routeKind = routerHead.ids[routeOrder[0]];
      const route = { kind: routeKind, scores: [routeRes.scores[0], routeRes.scores[1]] };

      const kind = mode === 'auto' ? routeKind : (mode === 'overview' ? 'micro' : mode);
      if (kind === 'gross') {
        const ptp = Math.max(routeRes.scores[0], routeRes.scores[1]) - Math.min(routeRes.scores[0], routeRes.scores[1]);
        const warnings = [GROSS_UNSUPPORTED_NOTE];
        if (mode === 'auto' && ptp < 0.32) warnings.push('图像类型不明确，可手选切片或大体重试。');
        return {
          kind: 'gross', mode, site: '', match: null, top: [], note: warnings.join(' '), weak: true,
          elapsed: secondsSince(t0), tiles: 0, preview: null, unsupported: true, route,
          engine: ENGINE_VERSION
        };
      }

      // ---- overview：额外组织裁剪嵌入（0.65*overview + 0.35*crop） ----
      if (mode === 'overview') {
        const box = overviewBox(pixel160);
        if (box) {
          const bx0 = pyRound((box.x0 * width) / PIXEL_SIDE);
          const by0 = pyRound((box.y0 * height) / PIXEL_SIDE);
          const bx1 = pyRound((box.x1 * width) / PIXEL_SIDE);
          const by1 = pyRound((box.y1 * height) / PIXEL_SIDE);
          const bw = bx1 - bx0, bh = by1 - by0;
          if (bw > 0 && bh > 0) {
            const regionViews = viewsFromRaster(rgb, width, height, [bx0, by0, bw, bh]);
            throwIfAborted(signal);
            const regionEmbed = await this._embedViews(regionViews, signal);
            for (let d = 0; d < EMBED; d++) embed[d] = 0.65 * embed[d] + 0.35 * regionEmbed[d];
          }
        }
      }

      // ---- 选定头排序 ----
      const head = this._heads[kind];
      const res = rankHead(head, embed);
      const order = topIndices(res.scores, 5);
      const best = order[0];
      const margin = order.length > 1 ? res.scores[order[0]] - res.scores[order[1]] : 0;
      const similarity = res.near[best];
      const cid = head.ids[best];

      const warnings = [];
      if (margin < 0.12 || similarity < 0.26) warnings.push('候选接近或匹配较弱，请核对原图。');
      if (mode === 'auto') {
        const ptp = Math.max(routeRes.scores[0], routeRes.scores[1]) - Math.min(routeRes.scores[0], routeRes.scores[1]);
        if (ptp < 0.32) warnings.push('图像类型不明确，可手选切片或大体重试。');
      }
      if (head.groups[best] < 3) warnings.push('该类训练来源不足 3 组，仅作相似图参考。');
      if (cid === 'normal') warnings.push('仅表示当前视野更像正常对照，不能排除其他区域有病变。');
      if (!warnings.length) warnings.push('请结合教材要点核对。');

      const top = order.map((j) => ({
        id: head.ids[j],
        name: head.names ? head.names[j] : head.ids[j],
        score: roundScore(res.scores[j]),
        groups: head.groups[j]
      }));

      return {
        kind, mode, site: '', match: null, top,
        note: warnings.join(' '),
        weak: margin < 0.12 || similarity < 0.26,
        elapsed: secondsSince(t0),
        tiles: 0,
        preview: null,
        route,
        engine: ENGINE_VERSION
      };
    } finally {
      try { drawable.release && drawable.release(); } catch { /* ignore */ }
    }
  }
}

/** 兼容导出：主页面可任选 SliceEngine / StudyEngine / default。 */
export { SliceEngine as StudyEngine };
export default SliceEngine;
export { ENGINE_VERSION };

/**
 * 仅供测试/调试（非稳定 API）：直接拿到某张图的 6 视图张量，或某个头的原始排序分。
 */
export const internal = {
  decodeDrawable,
  readRasterRGB,
  viewsFromRaster,
  viewsFromSource,
  pilResample,
  readPixels160,
  assertUsablePixels,
  poolZ,
  combineEmbedding,
  rankHead,
  topIndices,
  overviewBox,
  F16_LUT
};
