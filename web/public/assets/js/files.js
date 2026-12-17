// Local-only file helpers. Nothing in this module sends file bytes anywhere.

export const SUPPORTED_EXTENSIONS = ['jpg', 'jpeg', 'png', 'bmp', 'webp', 'tif', 'tiff'];
export const ACCEPT_LABEL = 'JPEG、PNG、BMP、WebP、TIFF';

let localSequence = 0;

export function extensionOf(name = '') {
  const dot = name.lastIndexOf('.');
  return dot >= 0 ? name.slice(dot + 1).toLowerCase() : '';
}

export function isSupportedName(name = '') {
  return SUPPORTED_EXTENSIONS.includes(extensionOf(name));
}

export function isTiffName(name = '') {
  const ext = extensionOf(name);
  return ext === 'tif' || ext === 'tiff';
}

export function localFileKey(file) {
  let relative = '';
  try {
    relative = file.webkitRelativePath || file._relPath || '';
  } catch {
    relative = '';
  }
  return `local:${relative}|${file.name}|${file.size}|${file.lastModified}`;
}

export function makeDemoItem(entry) {
  return {
    id: `demo:${entry.file}`,
    name: entry.displayName || entry.file,
    kind: entry.kind,
    builtIn: true,
    url: `./demo/${encodeURIComponent(entry.file)}`,
    _objectUrls: []
  };
}

export function makeLocalItem(file, { forAlbum = false } = {}) {
  const url = URL.createObjectURL(file);
  const id = forAlbum
    ? localFileKey(file)
    : `local:${Date.now()}:${++localSequence}`;
  return {
    id,
    key: forAlbum ? localFileKey(file) : undefined,
    name: file.name,
    file,
    builtIn: false,
    url,
    _objectUrls: [url]
  };
}

export function disposeItem(item) {
  if (!item) return;
  const urls = Array.isArray(item._objectUrls) ? item._objectUrls : [];
  for (const url of urls) {
    if (typeof url === 'string' && url.startsWith('blob:')) {
      try { URL.revokeObjectURL(url); } catch { /* already gone */ }
    }
  }
  if (Array.isArray(item._objectUrls)) item._objectUrls.length = 0;
  item._tiffUrl = null;
}

/**
 * Decode only the first frame of a TIFF using the bundled UTIF decoder.
 * Returns a blob URL for the decoded bitmap. Everything stays in this tab.
 */
export async function resolveDisplayUrl(item) {
  if (item._resolvedUrl) return item._resolvedUrl;
  if (!isTiffName(item.name)) return item.url;
  if (item._tiffUrl) return item._tiffUrl;
  const UTIF = window.UTIF;
  if (!UTIF) throw new Error('TIFF 解码器未载入');
  let buffer;
  if (item.file) {
    buffer = await item.file.arrayBuffer();
  } else {
    const response = await fetch(item.url);
    if (!response.ok) throw new Error('无法读取 TIFF');
    buffer = await response.arrayBuffer();
  }
  const ifds = UTIF.decode(buffer);
  if (!Array.isArray(ifds) || !ifds.length) throw new Error('无效的 TIFF');
  const ifd = ifds[0];
  // UTIF exposes TIFF tags before decodeImage and adds width/height afterwards.
  const tagWidth = ifd.width || (Array.isArray(ifd.t256) ? ifd.t256[0] : 0);
  const tagHeight = ifd.height || (Array.isArray(ifd.t257) ? ifd.t257[0] : 0);
  if (!tagWidth || !tagHeight) throw new Error('TIFF 缺少尺寸');
  if (tagWidth * tagHeight > 120_000_000) throw new Error('图片过大');
  UTIF.decodeImage(buffer, ifd);
  const width = ifd.width || tagWidth;
  const height = ifd.height || tagHeight;
  const raw = UTIF.toRGBA8(ifd);
  const bytes = raw instanceof Uint8ClampedArray
    ? raw
    : new Uint8ClampedArray(raw.buffer || raw, raw.byteOffset || 0, raw.byteLength || raw.length);
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d', { alpha: true });
  if (!context) throw new Error('无法创建画布');
  if (bytes.length < width * height * 4) throw new Error('TIFF 图像数据不完整');
  context.putImageData(new ImageData(bytes, width, height), 0, 0);
  const blob = await new Promise((resolve, reject) => {
    canvas.toBlob((result) => result ? resolve(result) : reject(new Error('无法导出图像')), 'image/png');
  });
  const url = URL.createObjectURL(blob);
  item._tiffUrl = url;
  if (!Array.isArray(item._objectUrls)) item._objectUrls = [];
  item._objectUrls.push(url);
  return url;
}

export function loadImageElement(url) {
  return new Promise((resolve, reject) => {
    const probe = new Image();
    probe.decoding = 'async';
    probe.onload = () => resolve(probe);
    probe.onerror = () => reject(new Error('图片无法读取'));
    probe.src = url;
  });
}

/**
 * The recognition engine accepts a File/Blob decodable by the browser. TIFF is
 * decoded by UTIF for the on-page viewer, so hand the engine that in-memory PNG
 * blob instead of the original TIFF bytes. Everything still stays in this tab.
 */
export async function modelInputFor(file) {
  if (!isTiffName(file.name)) return file;
  const item = makeLocalItem(file);
  try {
    const url = await resolveDisplayUrl(item);
    const response = await fetch(url);
    if (!response.ok) throw new Error('TIFF 解码失败');
    return await response.blob();
  } finally {
    disposeItem(item);
  }
}

export function fileListFromInput(input) {
  const files = Array.from(input.files || []);
  // Reset so choosing the same file(s) again still fires a change event.
  try { input.value = ''; } catch { /* ignore */ }
  return files;
}

async function readAllDirectoryEntries(reader) {
  const all = [];
  // Chromium returns at most ~100 entries per call; keep reading until empty.
  for (let guard = 0; guard < 500; guard += 1) {
    const batch = await new Promise((resolve, reject) => {
      reader.readEntries((entries) => resolve(entries), (error) => reject(error));
    });
    if (!batch.length) break;
    all.push(...batch);
  }
  return all;
}

async function walkEntry(entry, out) {
  if (!entry) return;
  if (entry.isFile) {
    const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
    try {
      // A non-standard hint used only for dedupe and deterministic ordering.
      Object.defineProperty(file, '_relPath', {
        value: String(entry.fullPath || file.name).replace(/^\/+/, ''),
        configurable: true
      });
    } catch { /* File objects are normally extensible. */ }
    out.push(file);
    return;
  }
  if (entry.isDirectory) {
    const entries = await readAllDirectoryEntries(entry.createReader());
    for (const child of entries) await walkEntry(child, out);
  }
}

/**
 * Recursively collect dropped files and folders. Call synchronously inside the
 * drop handler: the DataTransferItemList is drained/cleared after the event.
 */
export async function collectDroppedFiles(dataTransfer) {
  if (!dataTransfer) return [];
  const handles = [];
  const items = Array.from(dataTransfer.items || []);
  if (items.length) {
    for (const item of items) {
      if (item.kind !== 'file') continue;
      let entry = null;
      try { entry = typeof item.webkitGetAsEntry === 'function' ? item.webkitGetAsEntry() : null; } catch { entry = null; }
      if (entry) handles.push(entry);
      else {
        const file = item.getAsFile && item.getAsFile();
        if (file) handles.push(file);
      }
    }
  } else {
    handles.push(...Array.from(dataTransfer.files || []));
  }
  const out = [];
  let sawDirectory = false;
  for (const handle of handles) {
    if (typeof handle.isFile === 'boolean') {
      if (handle.isDirectory) sawDirectory = true;
      await walkEntry(handle, out);
    } else if (handle instanceof File) {
      out.push(handle);
    }
  }
  if (sawDirectory) {
    out.sort((a, b) => String(a._relPath || a.name).localeCompare(String(b._relPath || b.name), 'zh-CN', { numeric: true, sensitivity: 'base' }));
  }
  return out;
}

export function sortFolderFiles(files) {
  return files.slice().sort((a, b) => String(a.webkitRelativePath || a.name).localeCompare(String(b.webkitRelativePath || b.name), 'zh-CN', { numeric: true, sensitivity: 'base' }));
}
