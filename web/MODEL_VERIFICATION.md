# PathoNova 2.2 浏览器本机切片识别引擎 — 验证报告

- 任务：共享任务树 `tree-b615a235bd5fc91b` / task `engine`（模型侧）。
- 日期：2026-12-17。
- 最终状态：**已落盘、已用真实 Edge 验证、已冻结**。冻结版 `web/public/assets/js/engine.js`：42,813 字节，`LastWriteTime = 2026-12-17 09:26:28`，SHA-256 `107bb42f321f2d60cf034f9359b60d4d1fea43cd4799f77582adcbbee6f4be3f`。自该时刻起未再改 `web/public` 下任何文件（本报告与 开发工作目录 `work/model-scout/`（不入库） 验证产物除外）。
- 未改动：`index.html`、`app.css`、`main.js`、`album.js`、`viewer.js`、`sky.js`、`sound.js`、既有测试（由主代理负责/已完成接入，最终 22 条 E2E 通过由主代理报告）。
- 核心结论：**真实 Edge 中单线程 WASM 可跑**。6 张本地 test-split micro 图 + 4 张公开 demo micro 图共 **10/10 的 Top-1 与原版 FP32 `StudyEngine.predict(path, mode='micro')` 相同**；Top-5 集合重合 48/50；首选分数最大绝对误差 0.0484（均值 0.0131）。auto 路由、overview 组织裁剪、质量门禁、取消、错误模式均验证；所有模型文件 < 95 MB，新增静态资源合计 **73.66 MB**。

---

## 1. 原版推理链（已实读源码）与浏览器移植

原版源码：`src/study_engine.py`、`src/study_vision.py`（另实读 `gross_v21.py` / `gross_labels.py` / `gross_lookup.py` 以评估 gross 可行性）。

### 1.1 原版切片推理（`mode='micro'`）

1. `open_input(path)`：普通图片 → `raster(path)` = `ImageOps.exif_transpose(...).convert('RGB')`，`patches=None`。
2. 质量门禁：`thumb=im.copy(); thumb.thumbnail((1700,1700))`；`pixels = thumb.resize((160,160))`（Pillow 默认 BICUBIC）；若 `min(im.size)<90`、`pixels.mean(-1).std()<4` 或 `(pixels.min(2)>244).mean()>.988` → 抛错「图片过小、近空白或缺少可见组织。请换一张清晰的图。」。
3. `study_vision.views(im, patches=None)`：
   - 若长边 > 2400：`im.thumbnail((2400,2400), Image.LANCZOS)`（内部默认 `reducing_gap=2.0`）；
   - `glob = as224(im)` = `im.resize((224,224), Image.BICUBIC)`；
   - `patches` 顺序：`for y in (0,.4) for x in (0,.4)`，每块 `crop((int(w*x), int(h*y), int(w*(x+.60)), int(h*(y+.60))))` 再 `as224`；即 `(y,x) = (0,0),(0,.4),(.4,0),(.4,.4)`；
   - 6 视图 = `[glob, glob[:,::-1], patch0, patch1, patch2, patch3]`。
4. 预处理：`mean=(.485,.456,.406)`、`std=(.229,.224,.225)`，`(arr/255-mean)/std`，NHWC→NCHW float32（lunit 与 dinov2 都用该组参数）。
5. 编码器：`lunit.onnx`、`dinov2.onnx`，`net.run(['z'], {'x': inputs(arr,k)})`，一次 batch=6；每个输出 `z` 为 6×768。
6. `pool(z) = concat(norm(z[:2].mean(0)), norm(z[2:].mean(0)))`（每段 768 维、L2 归一，下限 1e-7）；`embed = [pool_lunit(1536) | pool_dinov2(1536)]` = 3072 维。
7. `combine(x, center, gain)`：`x.reshape(1,2,2,768)` → 减 `center` → 每 768 分块 L2 归一 → 乘 `gain`（本轮 heads 的 gain 全 1）→ 拼回 3072 并整体 L2 归一。
8. `ranking(data, x)`：
   - `cos = xx @ memory.T`；`near[i] = max_{labels[j]==i} cos[j]`（每类等票）；
   - `visual = xx @ coef`；`text = norm(visual @ anchors) @ anchors.T`；
   - `visual_z = visual / max(||visual||, 1e-6)`；
   - `score = (1-w)*visual_z + w*text + knn*near`，`mix = [0.18, 0.6]`（micro 与 router 相同）。
9. `router` 同构（2 类 `['gross','micro']`），在**未做 overview 混合**的 xx 上排序；`mode='auto'` 时 `kind=router top1`。`mode='overview'` 时 `kind='micro'`；若 160×160 上 H&E 组织掩码 `(R-G>9)&(B-G>3)&(mean<236)` 的 bbox 面积 < 83%×160² 且短边 > 24 且像素数 > 100，则从**原图**裁剪该 bbox（PIL 先按浮点 box 取整）重新 `embed(views(region))`，`xx = .65*xx + .35*xx_region`。
10. 输出：`top5 = argsort(-score)[:5]`，`score` 四舍五入 4 位；`margin=top1-top2`；`similarity=near[best]`；`weak = margin<.12 or similarity<.26`；警告文案（接近/弱匹配、来源<3组、normal 提示等）与 `[]` 时默认「请结合教材要点核对。」；`elapsed` 用 `time.monotonic()` 计秒保留 2 位。
11. `site` 仅在 `kind=='gross'` 时生效（`if kind!='gross': site=''`）；所以 micro 模式忽略 site 与原版一致。
12. `retrieve()` 的 `atlas_pixels` 近邻检索是**独立于模型分数的本地图谱匹配**，本轮未移植（见 §8）。

### 1.2 `engine.js` 的对应实现

`web/public/assets/js/engine.js`（ES module，无第三方 JS 依赖；动态加载本地 `assets/vendor/ort/ort.wasm.min.mjs`）：

| 原版 | JS |
| --- | --- |
| `open_input/raster` | `decodeDrawable()`：File/Blob/URL/ImageBitmap/`<img>`/canvas/ArrayBuffer → `createImageBitmap(blob,{imageOrientation:'from-image'})`，失败回退 `<img>.decode()`；EXIF 方向在解码时应用 |
| `thumb.thumbnail(1700)` + `resize(160)` | `readPixels160()`：Pillow 风格 BICUBIC（长边>1700 先 BICUBIC 缩到 fit） |
| `views()` 的 BICUBIC 224、LANCZOS 2400 | `pilResample()`（Pillow 10.4 `Resample.c` 的移植：support 抗锯齿缩放、22-bit 定点系数、先横后纵两遍卷积、`clip8`）；`viewsFromRaster()` 负责 6 视图与顺序 |
| `inputs(arr,k)` | `writeView()`：float32 CHW，`(v/255-mean)/std` |
| `views → 两编码器 → pool → concat` | `_embedViews()`：batch=6 的 `ort.Tensor('float32',...,[6,3,224,224])`，`poolZ()` 与 `combineEmbedding()` |
| `ranking()` / `router` / `overview` | `rankHead()`（memory 近邻 + coef 线性 + anchor 文本融合）、`overviewBox()` + 0.65/0.35 混合 |
| 警告/weak | 逐条复刻原版中文文案与阈值 |

关键实现细节：

- `manifest.json` 中 `coefT` 是原 `coef` 的转置（类×3072），便于按类点积；数值等价。
- `memory`、`coefT`、`anchors` 用 float16 存储、加载时转 float32；`center/gain` 保持 float32，`labels` int32。
- `viewsFromRaster` 的裁剪框先按原版 `int()` 规则取整（`Math.trunc`），并把 60% 窗口/偏移按 `(y 外层, x 内层)` 顺序映射；`overview` 的 bbox 由 160×160 像素计算，随后用 Pillow 的 round-half-even 复刻 `Image.crop(float box)` 的取整。
- 缩放系数必须在**局部坐标系**（`in0=0, in1=sw/sh`）里计算：Pillow 的 `(int)(center-support+0.5)` 截断发生在 clamp 之前；若直接传全图 box 坐标，裁剪块边缘会多取 1 像素（已定位并修复；修复后与 PIL 视图逐像素一致，见 §5.4）。

### 1.3 量化与头文件转换（本地原始模型，无再训练）

- 原始 ONNX：`models/study/lunit.onnx`（86,814,800 B；opset 16；SHA-256 `11b8f0bb…`）、`models/study/dinov2.onnx`（86,777,822 B；opset 16）。两者均为 PyTorch 1.13.1 导出的 torch_jit 图，输入 `x [batch,3,224,224]`、输出 `z [batch,768]`。
- 量化：`onnxruntime.quantization.quantize_dynamic`（onnxruntime 1.31.0 / onnx 1.23.2）：
  - `op_types_to_quantize=['MatMul']`、`extra_options={'MatMulConstBOnly': True}`、**`per_channel=True`**、`weight_type=QInt8`；
  - MatMul 权重 per-channel INT8；激活经 `DynamicQuantizeLinear` 动态量化；其余 Conv/LayerNorm/Softmax/GELU 等保留 FP32；opset 仍为 16；
  - 两个模型各 23.4 MB（原 86.8 MB）。**未重新训练/微调**，未用外部数据校准。
- 变体选择：先试 per-tensor 动态 INT8（Top-1 6/6 但 Top-5 同序仅 3/6，首选分误差最大 0.043）；后试 `all_perchannel`（Top-5 同序 4/6、集合 5/6、首选分误差最大 0.0136，emb cosine ≥0.9859）→ 主代理确认采用。其余变体（QUInt8、reduce_range、MLP-only、attn-only 等）结果保存在 `quant_variants.json`，仅作评估，未交付。
- 头文件：`micro.npz`、`router.npz` → `heads.bin` + `manifest.json`（导出脚本 `export_heads.py`）。`memory/coef/anchors` float32→float16（约 1/2 大小、精度无损于排序），`center/gain` float32，`labels` int32；`ids/names/groups/mix` 放 manifest（names 来自本地 `book.json`，仅文本，无图片）。float16 头精度实测：6/6 Top-5 同序，首选分误差 ≤0.0001。
- 许可与许可文本见 `web/public/models/NOTICE.md` 与 `web/public/models/licenses/`（Lunit 非商业许可全文、DINOv2 Apache-2.0 全文、onnxruntime-web MIT 全文）；NOTICE 写明来源固定 revision、已量化/转换、非商业限制与署名链接。

---

## 2. 文件清单与大小

### 2.1 `web/public/models/`（8 个文件，58,689,863 B）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `lunit.int8.onnx` | 23,446,409 | Lunit ViT-Small/16 DINO；动态 INT8 per-channel（MatMul），opset 16；SHA-256 `2727e32d376b2c2d64e432bfe44081b8a5ad40feea65a5331c8698f48ce95e1d` |
| `dinov2.int8.onnx` | 23,476,320 | DINOv2-Small；同法量化；SHA-256 `5e428fd48cca3ebbe797c2162911623a533784e74a7580e12bb01d8d8c108d58` |
| `heads.bin` | 11,724,084 | micro（851×3072 memory 等）+ router（1010×3072 memory 等）小端二进制；SHA-256 `6ba74c5ebbedc92d6a75de90840d3616ccf6d6f709ae51989b20d589cf7ff95a` |
| `manifest.json` | 8,400 | 数组偏移/shape/dtype、ids/names/groups/mix、编码器信息、量化与输入说明；SHA-256 `69b6008a6b01ec5f46b37fe0c33cea3b5ac2e968aeba9570888a96c10ff2d168` |
| `licenses/lunit_LICENSE.txt` | 13,510 | Lunit Public License 全文（非商业） |
| `licenses/dinov2_LICENSE.txt` | 11,359 | Apache-2.0 全文 |
| `licenses/onnxruntime-web_LICENSE.txt` | 1,073 | MIT 全文（Microsoft） |
| `NOTICE.md` | 8,708 | 来源/改动/量化/许可/限制说明；SHA-256 `7458e91cff1a4967230d663dd261a5534a7a6f11f967981f6dc369eff3fa656e` |

### 2.2 `web/public/assets/vendor/ort/`（3 个文件，14,927,315 B）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `ort.wasm.min.mjs` | 53,725 | onnxruntime-web 1.31.1 wasm-only ESM 入口（无 CDN） |
| `ort-wasm-simd-threaded.mjs` | 24,738 | 同版本 Emscripten JS glue（单线程时也由此加载） |
| `ort-wasm-simd-threaded.wasm` | 14,848,852 | WASM 二进制；SHA-256 `4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d` |

### 2.3 `web/public/assets/js/engine.js`（1 个文件，42,813 B）

冻结版 SHA-256 `107bb42f321f2d60cf034f9359b60d4d1fea43cd4799f77582adcbbee6f4be3f`。**全部新增静态资源合计 73,659,991 B = 73.66 MB（70.25 MiB）**；最大单文件 23,476,320 B（dinov2.int8.onnx）< 95 MB。`models/` 不含任何图片或数据集；验证用本地图未复制进 `web/public`。

> 注：开发工作目录 `work/model-scout/`（不入库） 不在发布内容内（开发/验证脚本与中间产物）。

---

## 3. API 与接入

```js
import { SliceEngine } from './assets/js/engine.js';   // 也可用 StudyEngine 或 default

const engine = new SliceEngine();        // 可选 { modelBase, ortBase, threads }
engine.ready;                            // boolean（load 完成后 true）
await engine.load((p) => {
  // p = { phase:'download'|'init'|'ready', percent:0..100, overall, loaded, total,
  //       file, fileLoaded, fileTotal, message }
  // percent 为总进度（单调递增 0→100）；loaded/total 为 58,646,813 B 的字节进度
});

const result = await engine.predict(fileOrBlobOrUrl, {
  mode: 'auto',           // 'auto' | 'micro' | 'overview' | 'gross'；默认 'micro'
  site: '',               // 与原版一致：micro/overview 下无效（site 仅在 gross 时生效）
  signal: abortController.signal   // 可选；已 abort 的 signal 抛 AbortError
});
```

返回结构（与主代理已接入的字段一致）：

```js
{
  kind: 'micro',                 // auto 路由到大体时为 'gross'，此时 unsupported:true 且 top:[]
  mode: 'auto',
  site: '',
  top: [{ id, name, score, groups }, ...],  // 最多 5；name 来自 book.json（可缺，页面可再补）
  note: '请结合教材要点核对。',      // 原版警告文案拼接
  weak: false,                    // margin<.12 || similarity<.26
  elapsed: 3.7,                   // 秒（含解码/预处理/推理/排序），2 位小数
  tiles: 0,                       // 普通整图（浏览器不处理 WSI 瓦片）
  preview: null,                  // 不返回图像数据；页面已有原图
  route: { kind:'micro', scores:[grossScore, microScore] },
  match: null,                    // 未移植 atlas 本地匹配（见 §8）
  engine: '2.2.0-web.1',
  // 仅 gross/不支持时：
  // unsupported: true, note: '本机网页演示未加载大体识别模型（…）…'
}
```

- **输入**：`File` / `Blob`（最常见）；同源或允许 CORS 的 URL（`predict('/demo/x.jpg')` 内部 `fetch` 该 URL，仍不向服务器上传图片）；`ImageBitmap` / `HTMLImageElement` / canvas / `ArrayBuffer`（ArrayBuffer 被视作图片字节）。
- **错误**：非法 mode → `Error('不支持的模式')`；过小/近空白 → 原版中文错误文案；无法解码 → 中文提示。错误不污染队列（后续 predict 仍可执行）。
- **取消**：`signal` 在排队前、解码后、每次编码器 await 之间检查；已经开始的单次 WASM 计算是同步/不可中断的（AbortSignal 会在该次计算返回后生效）。已验证预取消抛 `AbortError`。
- **并发**：`predict` 在内部用 promise 链**串行化**（前一个失败不会阻断后一个）；不要指望并行加速。`load()` 多次调用复用同一 Promise/session。`dispose()` 释放会话后可重新 `load()`。
- **自动加载**：`predict` 前若未加载会自动 `await this.load()`（该路径不会传 onProgress 回调；推荐页面显式 `load(cb)` 以显示进度）。
- **进度**：94 次事件（约 0.5 s 下载 58.6 MB 本地服务）；页面回调用异常被忽略。`loadInfo = {totalBytes, downloadMs, initMs, loadMs}` 可读。
- 额外导出：`ENGINE_VERSION`；`internal`（测试/调试用，非稳定 API：`viewsFromRaster`、`pilResample`、`rankHead`、`poolZ` 等）。

主页面接入现状（由主代理完成，本轮只读确认）：`main.js` 动态 `import('./engine.js')` → `new Engine()` → `instance.load(report)` → `predict(file,{mode,site})`，已通过其 21 条 E2E 测试。

---

## 4. 真实浏览器验证方法

- 环境：Windows；Playwright 来自 `web/node_modules`；`chromium.launch({ channel:'msedge', headless:true })` → **Microsoft Edge 159.0.4402.55**；视口 1280×900。
- 服务：`node web/scripts/serve.mjs`（`web/public` 静态站，`http://127.0.0.1:4319`），**不发送 COOP/COEP**（模拟 GitHub Pages 单线程场景）。
- 打开真实首页（带站点 CSP），`page.evaluate(async () => { const m = await import('/assets/js/engine.js'); ... })`，在页面上下文加载模型、构造 `File`/调用 `predict`。最后两次完整运行的 console 无 error/warning、`pageerror` 0。
- 输入：6 张 `study_index.csv` 中 `split=test, kind=micro` 的本地图片（不同类别；路径记录在 `val_items.json`，**从未复制进 `web/public`**）；通过 Playwright 把本地字节 base64 传入页面后构造成内存 `File`（不经过任何 HTTP 上传）；另用 4 张公开 demo micro 图以 `predict('/demo/…')`（同源 URL 输入）验证。
- 另跑：2 张 test 图的 `auto` 与 2 张图的 `overview`；对 overview 裁剪会被触发的 2 张图（colorectal 测试图、demo `micro_normal_ileum_he.jpg`）补测 overview；对 `gross_lipoma.jpg` 做 auto 路由；空白 64×64 图/预取消/非法 mode 的守卫；请求与 console 记录。
- 证据：`browser_results.json`（主验证，09:27:36）、`browser_verify_pil2.log`、`browser_overview.json`、`browser_full_scores.json`、`final_metrics.json`。

> 本轮模型文件最终版（09:21:29 导出）与冻结版 engine.js（09:26:28）对应的浏览器验证在 09:27–09:28 完成；之后未改 public 资产，只做了只读的全 34 类分数导出（09:30，`browser_full_scores.json`）。

---

## 5. 验证结果

### 5.1 6 张 test-split micro 图：浏览器（INT8）vs 原版 FP32 `StudyEngine.predict(path, mode='micro')`

原版基线：仓库 Python 3.8.15 + onnxruntime 1.19.2（5 线程），用未改动的 `StudyEngine.predict` 输出（`baseline_python.json`）。浏览器：`predict(file,{mode:'micro'})`。

| 图片（标签） | 原版 Top-1 / 分 | 浏览器 Top-1 / 分 | Top-1 同 | Top-5 同序 | Top-5 共同 | \|ΔTop-1分\| | ρ₅ | ρ₃₄ | 浏览器 ms |
| --- | --- | --- | :---: | :---: | :---: | ---: | ---: | ---: | ---: |
| acute_suppurative_appendicitis | acute_suppurative_appendicitis 0.9893 | acute_suppurative_appendicitis 0.9846 | ✅ | ✅ | 5/5 | 0.0047 | 1.000 | 0.9924 | 3831 |
| colorectal_adenocarcinoma | normal 0.6327 | normal 0.6503 | ✅ | ❌ | 4/5 | 0.0176 | 0.800 | 0.9642 | 3803 |
| gastric_adenocarcinoma | gastric_adenocarcinoma 1.3893 | gastric_adenocarcinoma 1.3871 | ✅ | ❌ | 5/5 | 0.0022 | 0.900 | 0.9899 | 3694 |
| normal | hepatocellular_carcinoma 1.1273 | hepatocellular_carcinoma 1.1147 | ✅ | ✅ | 5/5 | 0.0126 | 1.000 | 0.9905 | 3502 |
| lobular_pneumonia | lobular_pneumonia 1.1476 | lobular_pneumonia 1.1341 | ✅ | ❌ | 5/5 | 0.0135 | 0.900 | 0.9972 | 3698 |
| hepatocellular_carcinoma | hepatocellular_carcinoma 1.3092 | hepatocellular_carcinoma 1.2917 | ✅ | ✅ | 5/5 | 0.0175 | 1.000 | 0.9936 | 3752 |

- **Top-1：6/6 相同**；Top-5 同序 3/6；Top-5 集合重合 29/30；首选分平均绝对误差 0.0114、最大 0.0176；全 34 类 Spearman ρ 均值 0.9880、最小 0.9642。
- `weak` 与 `note` 一致：colorectal 图原版与浏览器都判 `weak=true`（原版 Top-1/Top-2 差 0.019，属近似平票），note 都是弱匹配文案；其余均 `weak=false`、note「请结合教材要点核对。」。
- `route`：6/6 浏览器 router Top-1 = `micro`，与原版 `route.id` 一致；router 分数近似（如 micro 分 1.462 vs 原版 1.459）。
- 6 张图浏览器端耗时 3502–3831 ms（均值 3713 ms）；原版 `predict.elapsed` 0.50–0.56 s（均值 0.52 s，5 线程）。

### 5.2 4 张公开 demo micro 图：浏览器 vs 主代理提供的原版 FP32 基线

| 图片 | 原版 Top-1 / 分 | 浏览器 Top-1 / 分 | Top-1 同 | Top-5 同序 | 共同 | \|ΔTop-1分\| | ρ₅ | 浏览器 ms |
| --- | --- | --- | :---: | :---: | :---: | ---: | ---: | ---: |
| micro_breast_cancer_he.jpg | invasive_breast_carcinoma 0.8642 | invasive_breast_carcinoma 0.8580 | ✅ | ✅ | 5/5 | 0.0062 | 1.000 | 4069 |
| micro_liver_cholestasis_he.jpg | hepatocellular_carcinoma 0.9207 | hepatocellular_carcinoma 0.9173 | ✅ | ✅ | 5/5 | 0.0034 | 1.000 | 4254 |
| micro_normal_ileum_he.jpg | normal 0.8849 | normal 0.9333 | ✅ | ❌ | 4/5 | 0.0484 | 0.200 | 3785 |
| micro_renal_corpuscle_he.jpg | colorectal_adenocarcinoma 0.8150 | colorectal_adenocarcinoma 0.8101 | ✅ | ❌ | 5/5 | 0.0049 | 0.900 | 3491 |

- **Top-1：4/4 相同**；Top-5 同序 2/4；集合 19/20；平均首选分误差 0.0157，最大 0.0484（`micro_normal_ileum_he.jpg`，量化后分数整体上移，Top-1 不变、第 2–5 名换位）。demo 耗时 3491–4254 ms（均值 3900 ms）。
- 合计 10 张：Top-1 10/10；Top-5 同序 5/10；集合 48/50；平均首选分误差 0.0131。

### 5.3 浏览器 vs Python 的同一份 INT8 权重（分离“浏览器实现误差”与“量化损失”）

用交付的 `lunit.int8.onnx`/`dinov2.int8.onnx` 在 ORT 1.31.0（Python，1 线程）上对**同一份 PIL 视图**重算，与浏览器结果比较：

| 图片 | Python INT8 Top-1 分 | 浏览器 Top-1 分 | \|Δ\| | Top-5 同序 |
| --- | ---: | ---: | ---: | :---: |
| acute | 0.9897 | 0.9846 | 0.0051 | ✅ |
| colorectal | 0.6429 | 0.6503 | 0.0074 | ✅ |
| gastric | 1.3887 | 1.3871 | 0.0016 | ❌ |
| normal | 1.1137 | 1.1147 | 0.0010 | ✅ |
| lobular | 1.1438 | 1.1341 | 0.0097 | ✅ |
| hepatocellular | 1.3040 | 1.2917 | 0.0123 | ✅ |

- Top-1 6/6 相同、Top-5 同序 5/6；分数差 0.0010–0.0123。→ 浏览器 JS 复刻 + WASM 与 Python CPU EP 一致到 ~0.01 量级；与 FP32 的残余差距主要来自量化本身（WASM 与 CPU EP 的数值累加次序也有微小差异）。

### 5.4 预处理像素对齐（Pillow 重采样移植）

- 早期用 canvas 高质量缩放时，浏览器 6 视图对 PIL 视图的像素平均绝对差约 1.0–1.7 灰阶（差异足够让弱样本 Top-1 翻转，如 colorectal 在 canvas 版为 esophageal，而原版为 normal）。
- 移植 Pillow `Resample.c` 后，对首张 test 图（994×745）的 6 个视图与 Python `views_*.npy` 全量比较：像素空间平均绝对差 **≤ 0.000005 灰阶**（float32 舍入级别），即逐像素一致（JPEG 解码在 Edge 与 PIL 上也一致到该精度）。overview 的 region 视图（colorectal、normal_ileum）同样逐像素一致。
- 头文件 float16 化：Top-5 同序 6/6、首选分误差 ≤0.0001（`head_f16_probe.py` 结果）。

### 5.5 模式与边界

| 检查 | 结果 |
| --- | --- |
| `auto`：2 张 test micro 图 | `kind='micro'`，Top-5 与 `mode='micro'` 完全一致；route 正确 |
| `auto`：`/demo/gross_lipoma.jpg` | `kind='gross'`, `unsupported:true`, `top:[]`, note 说明未内置大体模型；无异常、无崩溃 |
| `overview`（裁剪未触发：lobular、hepatocellular） | 结果与 micro 完全相同（与 Python 原版一致：阈值未触发时不加裁剪嵌入） |
| `overview`（裁剪触发：colorectal 测试图） | 浏览器 Top-1 `normal 0.6249`；Python FP32 `lobular_pneumonia 0.6407`（weak=true，领先仅 0.0181）；Python INT8 同视图 `normal 0.6196`。→ 浏览器与 Python INT8 同 Top-1、差 0.0053；与原版 FP32 的 Top-1 差异是 INT8 在 weak 样本上的翻转（**已知限制**） |
| `overview`（裁剪触发：demo normal_ileum） | 浏览器 `normal 0.9329` vs Python FP32 `normal 0.9039` vs Python INT8 `normal 0.9327` → Top-1 同、浏览器≈INT8 |
| overview 耗时 | 触发裁剪时 7.33 s / 7.42 s（多一轮 6 视图嵌入，约 2× 时间） |
| 质量门禁（64×64 纯白 PNG） | 抛 `图片过小、近空白或缺少可见组织。请换一张清晰的图。` |
| 预取消 AbortSignal | 抛 `AbortError` |
| 非法 mode `'nope'` | 抛 `不支持的模式` |
| 请求审计（整页） | 53 个请求，全部同源 GET；0 跨源；0 非 GET；**0 上传**；模型/运行时仅 7 个文件各一次；本地验证图没有产生任何请求 |
| 页面异常 | `pageerror` 0；console error/warning 0（main 页 + 引擎加载） |

> 备注（已由主代理修复）：首次验证时 `web/scripts/serve.mjs` 未映射 `.wasm` MIME，ORT 报“streaming compile failed … falling back to ArrayBuffer instantiation”并二次下载 wasm（仍可正确推理）。主代理已在 `serve.mjs` 增加 `'.wasm': 'application/wasm'`；最后一次验证 console 干净、wasm 仅请求一次。GitHub Pages 本身对 `.wasm` 使用正确 MIME。

### 5.6 加载 / 推理性能

| 指标 | 数值 |
| --- | --- |
| 模块 import | 13–23 ms |
| 首次 `load()`（冷，localhost） | **1140 ms / 1652 ms**（两次完整运行）；其中下载 371–516 ms、ORT 会话初始化 769–1136 ms；`loadInfo.totalBytes=58,646,813` |
| 缓存/重复 `load()` | 复用同一 Promise/会话（不重下、不重建） |
| 每图 predict（micro，含解码+预处理+2×batch6 推理+排序） | 6 张 test：3502–3831 ms（mean 3713）；4 张 demo：3491–4254 ms（mean 3900） |
| overview（裁剪触发，多一轮嵌入） | 7329 / 7423 ms |
| 每图 predict（原版 Python，5 线程，CPU） | 0.50–0.56 s（mean 0.52 s） |
| 装载总流量 | 引擎实际下载 58.65 MB 模型/头 + 14.93 MB ORT wasm + 42.8 KB JS（另 manifest 8.4KB；license/NOTICE 不参与加载） |
| 单线程 WASM 可行性预验（Node，同一套 ORT 文件） | lunit.int8：session create 546 ms；batch=1 267 ms；batch=6 1318 ms |

（浏览器为 Microsoft Edge headless；不同机器/CPU 绝对数值会变化，量级为 3–4 s/图。）

---

## 6. 浏览器支持注意点

- **单线程 WASM，无需 COOP/COEP**：`ort.env.wasm.numThreads = 1`，`simd=true`，`proxy=false`；本验证服务器未发送 COOP/COEP，仍正常运行。若构造器传 `threads>1` 但页面未 `crossOriginIsolated`，代码自动回退为 1。多线程需要 COOP/COEP（GitHub Pages 不能自定义响应头），因此默认放弃。
- **CSP**：需允许 `'wasm-unsafe-eval'`（WebAssembly 编译）与 `connect-src 'self'`、`script-src 'self'`（动态 `import()` 本地 engine.js / ORT mjs）。页面未用 `eval`。ORT wasm 从同源目录按 `wasmPaths` 取，无 CDN。`worker-src 'self' blob:` 只有启用线程/proxy 才可能用到，当前路径不需要。
- **WASM 文件**：必须把 `ort.wasm.min.mjs` + `ort-wasm-simd-threaded.mjs` + `ort-wasm-simd-threaded.wasm` 三件一起放在 `assets/vendor/ort/`；不要只拷 .wasm。服务器应给 `.wasm` 正确 MIME（`application/wasm`）；否则 ORT 会回退 ArrayBuffer 实例化（会多一次下载与 console 提示，但可用）。
- **缓存**：应用层不写 IndexedDB / Cache Storage / localStorage；模型由浏览器 HTTP 缓存复用。`serve.mjs` 为 `cache-control: no-store`，本地每次刷新会重下（~58.6 MB，本地 0.4–0.5 s）；正式静态托管可配长缓存（文件名未带 hash，更新模型时需靠部署/缓存刷新）。`load()` 在页面内只执行一次。
- **主线程阻塞**：WASM 推理在页面主线程同步执行（Edge 实测每图 ~3.5 s 冻结风险，期间动画/输入会卡顿）。本轮**未**接 Web Worker / ORT proxy（主代理要求先保证单线程可跑，不改冻结的 API/布局）。建议 UI 在 `await predict` 前显示“识别中”状态，按钮防重复；如需流畅动画，可在后续把 engine 实例放进 module worker（engine.js 的 canvas 创建已兼容 OffscreenCanvas，但 `HTMLImageElement` 输入需改为 Blob/ImageBitmap）。
- **取消/并发**：见 §3。计算过程本身不可中断；`predict` 串行队列避免同一 session 并发调用。
- **图片格式**：依赖浏览器解码：JPEG/PNG/WebP/GIF/BMP 可用（`createImageBitmap`）；**不支持 TIFF / SVS / NDPI 等 WSI**（原版走 Pillow/OpenSlide）。页面已有 UTIF.js 的 TIFF 展示不自动等于引擎能读——如需要，可后续把解码后的 canvas/ImageBitmap 传给 `predict`（已支持这些输入类型）。EXIF 方向由 `createImageBitmap(..., {imageOrientation:'from-image'})` 处理，失败回退 `<img>.decode()`。彩色 ICC 配置文件由浏览器做色彩管理，可能使个别像素与 PIL 不同；透明 PNG 的 alpha 被直接丢弃（未合成白底），与原版 `convert('RGB')` 类似但边缘可能不同。
- **大图**：长边 > 2400 先 LANCZOS 缩到 2400（与 `views` 一致）；> 3600 万像素时先经 canvas 预览压到长边 4800 再读 RGB 以控内存（非逐像素对齐；正常照片不受影响）。Pillow `thumbnail` 内部的 `reducing_gap=2.0` 预 reduce 优化未逐像素复刻（本轮的验证图都 <1700，未触发）。
- **内存**：加载后常驻 ORT 会话（约几十 MB）+ 解码头（float32 后 ≈ 23 MB）+ 输入图像 RGBA/RGB 缓冲。12MP 手机照片约增加 80–100 MB 瞬时内存；大图建议提示。
- **浏览器兼容性**：只在 Edge 159（Chromium）实测；需支持 WebAssembly、BigInt 不必、`createImageBitmap`（有 `<img>` 回退）、Canvas 2D、动态 import。Firefox/Safari 未验证（Safari 对 `createImageBitmap` options / OffscreenCanvas 的细节可能不同）。
- **数学**：分数是排序分不是概率（可大于 1，如 1.39）；勿解释为置信度。`score` 展示保留 4 位小数；`elapsed` 秒。

---

## 7. 大体（gross）模型可行性（未纳入）

按原版 `study_engine.gross_rank` 与 `gross.npz`：

- `gross.npz` 的 `models = ['base','large']`，需要同时加载 **`base.onnx`（343,161,966 B）** 与 **`large.onnx`（1,213,432,068 B）**，并做多视角 `reduce_views` 特征，再按 12 个 key 的权重与 `dual` 融合；还依赖 `gross_lookup.npz`（12.2 MB）做本地检索。仅原始权重就 1.55 GB。
- 以本轮同一动态 INT8（per-channel，约 27% 体积比）粗估：base ≈ 90 MB（贴近单文件 95 MB 上限）、large ≈ 320 MB（远超单文件上限）；加上 head/检索表后超过网页预算，且每图要对 base+large 做多视角推理（浏览器单线程会到几十秒量级）。
- 结论：**不纳入浏览器版**。`mode:'gross'` 或 auto 路由到 gross 时返回 `kind:'gross'`, `unsupported:true`, `top:[]`, 明确 note；不返回任何伪候选。`gross` 相关文件（base/large/gross.npz/gross_lookup.npz）未复制进 `web/public`。

---

## 8. 未完成项与已知限制（24 小时内）

1. **overview 弱样本翻转（最重要）**：overview 触发的 `colorectal_adenocarcinoma` 测试图上，浏览器（=Python INT8 同视图：normal 0.6196 / 浏览器 0.6249）Top-1 为 `normal`，而原版 FP32 为 `lobular_pneumonia 0.6407`（原版自身 `weak=true`，领先仅 0.0181）。这是 INT8 量化在近似平票样本上的翻转，不是 overview 坐标/混合逻辑错误（Python INT8 与浏览器差 ≤0.0053，且未触发裁剪的 2 张图 overview 与 micro 完全一致）。若需严格跟随 FP32，可对 overview 换用 FP16/FP32 编码器或更保守量化（未做，因 95MB/体积约束与主代理已确认采用 per-channel INT8 方案）。其余 9 张 micro 图 Top-1 全部一致。
2. **量化导致的小幅排序变化**：Top-5 同序 5/10、集合 48/50；单张 demo `micro_normal_ileum_he.jpg` 首选分 +0.0484（Top-1 仍正确）。`micro` 的 Top-1 10/10 正确；分数非校准概率。
3. **大体模型未内置**（§7）；UI 需处理 `kind==='gross'` / `top:[]` / `unsupported:true`。
4. **`local_match`（atlas 本地匹配）未移植**：原版用 `atlas_pixels.npy`（851×32×32×3 int16 缩略图）与 book/atlas 做像素近邻返回 `match`。出于“不得把本地图谱图片作为公开静态资源”的约束，未把 atlas 像素数据放进 `web/public`；结果里 `match:null`。若主代理后续确有需要，可只把 32×32 量化指纹/ID 放服务端或另行评估合规，不在本轮范围。
5. **不处理 WSI / TIFF**（直接传 File 给 engine 会报解码错误；接受已解码的 canvas/ImageBitmap）；原版 `open_input` 的 OpenSlide 抽样瓦片路径、`patches` 提示「全片仅抽样部分组织…」在浏览器版不会出现（`tiles:0`）。
6. **主线程同步 WASM**（无 Worker/WebGPU 尝试）：推理期间页面会卡约 3.5 s；`AbortSignal` 不能打断正在跑的 WASM；无 `ort.env.wasm.proxy`。可接受但非流畅体验。
7. **多线程未启用**（默认 1 线程）；`threads` 参数在无 COOP/COEP 时自动回退；不提供自动探测多线程。
8. **预处理边界**：>2400 长边的 LANCZOS / >1700 的 160 缩略已用 Pillow 算法复刻，但 `thumbnail` 的 `reducing_gap` 预 reduce 未复刻（超大图可能有微小差异）；>3600 万像素先 canvas 压到 4800 长边（非精确）；ICC 色彩管理与透明 PNG 的 alpha 处理见 §6；JPEG 解码在本次 Edge 与 PIL 上除 float32 舍入外一致（实测 ≤5e-6 灰阶），但不保证所有 JPEG（渐进式/CMYK 等）都一致。
9. **浏览器覆盖**：只有 Edge 159 实测；Firefox/Safari、移动端未验证。移动端内存与耗时风险更高。
10. **离线/缓存**：无 Service Worker/离线包；模型需同源网络加载 58.6 MB；无应用层缓存（仅 HTTP 缓存）。
11. **未做**：WebGPU（`jsep` wasm 未带入）、FP16 编码器、mixed-precision 自动选择、Web Worker 集成、gross、WSI、TIFF 解码扩展。
12. **`site` 过滤**：micro/overview 下忽略（符合原版 `if kind!='gross': site=''`）；`gross` 不可用，故 site 过滤当前恒不生效。

---

## 9. 复现与验证脚本（开发工作目录 `work/model-scout/`，不入库）

| 文件 | 作用 |
| --- | --- |
| `baseline.py` / `baseline_python.json` / `baseline.log` | 原版 FP32 `StudyEngine` 对 6 张 test micro 图的 Top-5、耗时、embedding 与 views 保存 |
| `val_items.json` | 6 张 test 图的本地路径（验证用；不在 public） |
| `quantize.py` / `quant_variants.py` / `quant_variants.json` / `quant_variants.log` | 动态 INT8 量化（per-tensor → per-channel 等变体评估）；最终模型来自 `quant_variants/all_perchannel/` |
| `export_heads.py` / `models_inventory.json` | npz→`heads.bin`+`manifest.json`，拷贝 encoders / license；生成清单 |
| `head_f16_probe.py` | float16 头转换精度探针（6/6 同序，误差 ≤0.0001） |
| `browser_verify.mjs` / `browser_verify_pil2.log` / `browser_results.json` | Playwright+真实 Edge 主验证：加载、6 test + 4 demo、auto/overview、守卫、网络、视图 dump |
| `browser_overview.mjs` / `browser_overview.json` | overview 裁剪触发样本的浏览器结果 |
| `browser_region_dump.mjs` / `browser_region_views_*.f32.bin` | 浏览器 overview 裁剪区域 6 视图 dump，用于与 Python 逐像素比较 |
| `browser_full_scores.mjs` / `browser_full_scores.json` | 浏览器全 34 类分数导出（用于 ρ₃₄） |
| `overview_baseline.py` / `overview_baseline_python.json` | 原版 FP32 overview 模式基线 |
| `py_int8_overview.py` / `cmp_py_quant_browser.py` | Python INT8（同交付权重）重算，用于分离量化误差与浏览器实现误差 |
| `compare_views.py` / `compare_browser.py` / `final_metrics.py` / `final_metrics.log` | 对比、汇总与报告数字 |
| `public_demo_python_baseline.json` | 主代理提供的公开 demo 图原版 FP32 基线 |
| `ort_node_smoke.mjs`、`test_resampler.mjs`、`compare_views.py`、`pil_box_test.py` 等 | ORT-web wasm 的 Node 预验、Pillow 重采样逐像素对齐等过程探针 |

复现要点（不改变已冻结产物）：

1. 静态服务器：`cd web && node scripts/serve.mjs`（当前 `serve.mjs` 已含 `.wasm` MIME）；或任意把 `web/public` 挂在 HTTP 下、同源访问的服务器。
2. 浏览器验证：`cd work/model-scout && node browser_verify.mjs`（默认端口 4319；Playwright 用 `web/node_modules`，Edge 通过 `channel:'msedge'`）。
3. 原版基线：`cd work/model-scout && python baseline.py`（原仓库 Python 3.8 + onnxruntime 1.19.2）。
4. 量化（如需重做）：`D:\python\python.exe quant_variants.py` 中 `all_perchannel` 变体，或直接对原始 onnx 调 `quantize_dynamic(..., op_types_to_quantize=['MatMul'], per_channel=True, extra_options={'MatMulConstBOnly': True})`；再 `D:\python\python.exe export_heads.py`。

---

## 10. 附：6 张 test 图浏览器 vs 原版完整 Top-5

```
== acute_suppurative_appendicitis
 py: acute_suppurative_appendicitis 0.9893, granulation_tissue 0.7965, bacillary_dysentery 0.7566, liver_steatosis 0.6532, chronic_lung_congestion 0.5795
 js: acute_suppurative_appendicitis 0.9846, granulation_tissue 0.7901, bacillary_dysentery 0.7558, liver_steatosis 0.6658, chronic_lung_congestion 0.5680
== colorectal_adenocarcinoma  (原版 weak=true)
 py: normal 0.6327, lobular_pneumonia 0.6137, esophageal_squamous_cell_carcinoma 0.5803, papillary_thyroid_carcinoma 0.5089, invasive_breast_carcinoma 0.4973
 js: normal 0.6503, esophageal_squamous_cell_carcinoma 0.6334, lobular_pneumonia 0.5781, invasive_breast_carcinoma 0.5305, aortic_atherosclerosis 0.4689
== gastric_adenocarcinoma
 py: gastric_adenocarcinoma 1.3893, lymph_node_metastatic_carcinoma 0.5676, invasive_breast_carcinoma 0.5111, hepatocellular_carcinoma 0.4945, gastric_signet_ring_carcinoma 0.4117
 js: gastric_adenocarcinoma 1.3871, lymph_node_metastatic_carcinoma 0.5799, hepatocellular_carcinoma 0.4742, invasive_breast_carcinoma 0.4692, gastric_signet_ring_carcinoma 0.4210
== normal
 py: hepatocellular_carcinoma 1.1273, normal 0.6951, aortic_atherosclerosis 0.5607, skin_scc 0.4701, splenic_anemic_infarct 0.4396
 js: hepatocellular_carcinoma 1.1147, normal 0.6982, aortic_atherosclerosis 0.5639, skin_scc 0.4753, splenic_anemic_infarct 0.4520
== lobular_pneumonia
 py: lobular_pneumonia 1.1476, lobar_pneumonia 0.6797, gastric_adenocarcinoma 0.4783, chronic_gastric_ulcer 0.4596, chronic_lung_congestion 0.4518
 js: lobular_pneumonia 1.1341, lobar_pneumonia 0.6613, gastric_adenocarcinoma 0.5200, chronic_lung_congestion 0.4686, chronic_gastric_ulcer 0.4551
== hepatocellular_carcinoma
 py: hepatocellular_carcinoma 1.3092, portal_cirrhosis 0.7101, invasive_breast_carcinoma 0.5723, lymph_node_metastatic_carcinoma 0.5199, lobar_pneumonia 0.5118
 js: hepatocellular_carcinoma 1.2917, portal_cirrhosis 0.7073, invasive_breast_carcinoma 0.5846, lymph_node_metastatic_carcinoma 0.5374, lobar_pneumonia 0.5056
```

公开 demo 中 Top-5 顺序不同的 `micro_normal_ileum_he.jpg`：
```
 py: normal 0.8849, papillary_thyroid_carcinoma 0.6481, gastric_adenocarcinoma 0.6362, esophageal_squamous_cell_carcinoma 0.6082, colorectal_adenocarcinoma 0.4766
 js: normal 0.9333, esophageal_squamous_cell_carcinoma 0.6741, gastric_adenocarcinoma 0.6552, papillary_thyroid_carcinoma 0.5785, hepatocellular_carcinoma 0.3955
```

---

*报告完。冻结后状态：`engine.js`（09:26:28）与 `web/public/models`、`web/public/assets/vendor/ort` 未再变动；任何后续修复需由主代理解冻并在改后重跑 `work/model-scout/browser_verify.mjs` 与站点 E2E。*
