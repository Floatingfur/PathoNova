import { ImageViewer } from './viewer.js';
import {
  ACCEPT_LABEL, collectDroppedFiles, disposeItem, fileListFromInput, isSupportedName,
  loadImageElement, makeLocalItem, modelInputFor, resolveDisplayUrl
} from './files.js';
import { renderEvidence } from './evidence.js';

const KIND = { micro: '切片', gross: '大体标本' };
const escapeHtml = (value = '') => String(value).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

export function buildWarnings(raw, kind, mode) {
  if (raw.note) return raw.note;
  const warns = [];
  if (raw.weak) warns.push('候选接近或匹配较弱，请核对原图。');
  if (mode === 'auto' && raw.autoUncertain) warns.push('图像类型不明确，可手选切片或大体重试。');
  const top = raw.top || [];
  if (top.length && typeof top[0].groups === 'number' && top[0].groups > 0 && top[0].groups < 3) warns.push('该类训练来源不足 3 组，仅作相似图参考。');
  if (kind === 'gross') warns.push('跨标本识别较弱，建议对照课程图。');
  if (top[0]?.id === 'normal') warns.push('仅表示当前视野更像正常对照，不能排除其他区域有病变。');
  if (raw.wsiSampled) warns.push('全片仅抽样部分组织，可能漏掉小病灶。');
  if (!warns.length) warns.push('请结合教材要点核对。');
  return ' '.join(warns);
}

/** Shared logic for building the atlas-match button label and candidate warning. */
export function matchLabel(match) {
  if (!match) return '';
  const suffix = (match.note || '').includes('需核对') ? ' · 待核对' : '';
  return `${match.geometry ? '疑似同一原图' : '本地原图匹配'}  ·  ${match.name}${suffix}   ›`;
}

export function normalizePrediction(raw, book, { mode = 'micro', match = null } = {}) {
  if (!raw || !Array.isArray(raw.top) || !raw.top.length) throw new Error('未能得到识别候选，请重试或换一张清晰的切片图。');
  const kind = raw.kind === 'gross' ? 'gross' : 'micro';
  const top = raw.top.map((item) => ({
    id: item.id,
    name: item.name || book[item.id]?.name || item.id,
    score: item.score,
    groups: item.groups
  }));
  return {
    kind,
    top,
    site: raw.site || '',
    mode: raw.mode || mode,
    weak: Boolean(raw.weak),
    elapsed: Number(raw.elapsed) || 0,
    tiles: Number(raw.tiles) || 0,
    match,
    note: raw.note || buildWarnings(raw, kind, raw.mode || mode)
  };
}

export class RecognizerPage {
  constructor(app, { book, atlasIndex }) {
    this.app = app;
    this.book = book;
    this.atlasIndex = atlasIndex;
    this.page = document.getElementById('page-recognize');
    this.refs = {
      mode: this.page.querySelector('[data-recognize-mode]'),
      site: this.page.querySelector('[data-recognize-site]'),
      status: this.page.querySelector('[data-recognize-status]'),
      match: this.page.querySelector('[data-recognize-match]'),
      viewerRoot: document.getElementById('recognize-viewer'),
      viewerImg: this.page.querySelector('.viewer-img'),
      placeholder: this.page.querySelector('[data-recognize-placeholder]'),
      info: this.page.querySelector('[data-recognize-info]'),
      reset: this.page.querySelector('[data-recognize-action="reset"]'),
      caption: this.page.querySelector('[data-recognize-caption]'),
      list: this.page.querySelector('[data-candidate-list]'),
      warning: this.page.querySelector('[data-recognize-warning]'),
      evidence: this.page.querySelector('[data-recognize-evidence]'),
      lookup: this.page.querySelector('[data-recognize-action="lookup"]'),
      input: document.getElementById('recognize-file')
    };
    this.initialStatus = this.refs.status.textContent;
    this.initialInfo = this.refs.info.textContent;
    this.viewer = new ImageViewer(this.refs.viewerRoot, { metaEl: null });
    this.currentItem = null;
    this.currentFile = null;
    this.currentName = '';
    this.previewUrl = '';
    this.previewDataUrl = '';
    this.result = null;
    this.selected = -1;
    this.matchVector = null;
    this.localMatch = null;
    this.busy = false;
    this.token = 0;
    this._dragDepth = 0;
    this._bind();
    this._syncMode();
    this._buildSiteOptions();
  }

  _bind() {
    const p = this.page;
    p.addEventListener('click', (event) => {
      const button = event.target.closest('[data-recognize-action]');
      if (!button || button.disabled || !p.contains(button)) return;
      const action = button.dataset.recognizeAction;
      if (action === 'pick') {
        if (!this.busy) this.refs.input.click();
      } else if (action === 'paste') {
        this._pasteFromButton();
      } else if (action === 'rerun') {
        this.rerun();
      } else if (action === 'export') {
        this.exportReport();
      } else if (action === 'reset') {
        this.viewer.reset();
      } else if (action === 'lookup') {
        this.lookup();
      }
    });
    this.refs.match.addEventListener('click', () => this.matchJump());
    this.refs.mode.addEventListener('change', () => {
      this._syncMode();
      this.app.sound?.play('tap');
    });
    this.refs.input.addEventListener('change', () => {
      const files = fileListFromInput(this.refs.input);
      if (files.length) this.start([files[0]]);
    });
    this.refs.list.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-index]');
      if (!button) return;
      const index = Number(button.dataset.index);
      if (Number.isInteger(index) && index !== this.selected) {
        this.app.sound?.play('tap');
        this._selectCandidate(index);
      }
    });
    this.refs.list.addEventListener('keydown', (event) => {
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      if (!this.result || !this.result.top?.length) return;
      event.preventDefault();
      const dir = event.key === 'ArrowDown' ? 1 : -1;
      const next = Math.min(this.result.top.length - 1, Math.max(0, this.selected + dir));
      if (next !== this.selected) {
        this.app.sound?.play('tap');
        this._selectCandidate(next, { focus: true });
      }
    });
    document.addEventListener('paste', (event) => this._onPaste(event));
    this._bindDropZone(p, (files) => {
      const supported = files.filter((file) => isSupportedName(file.name));
      if (!supported.length) {
        this.app.notify(`没有找到支持的图片（${ACCEPT_LABEL}）。`);
        return;
      }
      this.start([supported[0]]);
    }, (active) => p.classList.toggle('is-dragover', active));
  }

  _bindDropZone(element, onFiles, setActive) {
    let depth = 0;
    const hasFiles = (event) => Boolean(event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files'));
    element.addEventListener('dragenter', (event) => {
      if (!hasFiles(event) || this.busy) return;
      event.preventDefault();
      depth += 1;
      setActive(true);
    });
    element.addEventListener('dragover', (event) => {
      if (!hasFiles(event) || this.busy) return;
      event.preventDefault();
      event.stopPropagation();
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
      setActive(true);
    });
    element.addEventListener('dragleave', (event) => {
      if (!hasFiles(event)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setActive(false);
    });
    element.addEventListener('drop', async (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      event.stopPropagation();
      depth = 0;
      setActive(false);
      if (this.busy) return;
      try {
        const files = await collectDroppedFiles(event.dataTransfer);
        if (!files.length) {
          this.app.notify('没有找到可读取的图片文件。');
          return;
        }
        onFiles(files);
      } catch {
        this.app.notify('读取拖入的内容失败，请改用「添加图片」。');
      }
    });
  }

  _buildSiteOptions() {
    const options = ['全部部位', '心脏', '肺及气管', '肝胆', '胃', '食管', '肠及阑尾', '肾及尿路', '脑及脑膜', '脾及淋巴', '甲状腺', '子宫及胎盘', '卵巢', '乳腺及外生殖器', '皮肤及软组织', '骨'];
    this.refs.site.replaceChildren();
    options.forEach((label, idx) => {
      const opt = document.createElement('option');
      opt.value = idx === 0 ? '' : label;
      opt.textContent = label;
      this.refs.site.appendChild(opt);
    });
  }

  _syncMode() {
    const gross = this.refs.mode.value === 'gross';
    this.refs.site.hidden = !gross;
    if (!gross) this.refs.site.value = '';
  }

  _onPaste(event) {
    if (!this.page.classList.contains('is-active') || this.busy) return;
    const items = event.clipboardData ? Array.from(event.clipboardData.items || []) : [];
    const imageItem = items.find((item) => item.kind === 'file' && item.type.startsWith('image/'));
    if (!imageItem) return;
    const file = imageItem.getAsFile();
    if (file) {
      event.preventDefault();
      this.start([file]);
    }
  }

  async _pasteFromButton() {
    if (this.busy) return;
    try {
      if (navigator.clipboard && typeof navigator.clipboard.read === 'function') {
        const items = await navigator.clipboard.read();
        for (const item of items) {
          const type = item.types.find((t) => t.startsWith('image/'));
          if (!type) continue;
          const blob = await item.getType(type);
          const ext = type.split('/')[1]?.replace('jpeg', 'jpg') || 'png';
          const file = new File([blob], `剪贴板图片.${ext}`, { type });
          this.start([file]);
          return;
        }
        this.app.notify('剪贴板中没有图片。');
        return;
      }
    } catch { /* permission denied or unsupported; guide the user to Ctrl+V */ }
    this.app.notify('请先复制图片，然后按 Ctrl + V 粘贴到本页。');
  }

  _setBusy(busy) {
    this.busy = busy;
    this.refs.mode.disabled = busy;
    this.refs.site.disabled = busy;
    for (const btn of this.page.querySelectorAll('[data-recognize-action="pick"], [data-recognize-action="paste"]')) btn.disabled = busy;
    if (busy) {
      this.refs.lookup.disabled = true;
    }
    this.refs.reset.disabled = false;
  }

  _clearResultUI() {
    this.refs.list.replaceChildren();
    this.refs.evidence.replaceChildren();
    this.refs.warning.textContent = '';
    this.refs.lookup.disabled = true;
    this.refs.lookup.textContent = '查看本地图谱';
    this.refs.match.hidden = true;
  }

  _disposeCurrent() {
    if (this.currentItem) disposeItem(this.currentItem);
    this.currentItem = null;
    this.currentFile = null;
    this.currentName = '';
    this.previewUrl = '';
    this.previewDataUrl = '';
    this.result = null;
    this.matchVector = null;
    this.selected = -1;
  }

  async start(files) {
    if (this.busy) return;
    const file = files.find((f) => isSupportedName(f.name)) || files[0];
    if (!file) return;
    if (!isSupportedName(file.name)) {
      this.app.notify(`请选择 ${ACCEPT_LABEL} 格式的图片。`);
      return;
    }
    const token = ++this.token;
    this._clearResultUI();
    this._setBusy(true);
    this.page.querySelector('[data-recognize-action="rerun"]').disabled = true;
    this.page.querySelector('[data-recognize-action="export"]').disabled = true;
    // Release the previous preview item after the viewer drops its reference.
    this.viewer.setItem(null);
    if (this.currentItem) disposeItem(this.currentItem);
    this.currentItem = makeLocalItem(file);
    this.currentFile = file;
    this.currentName = file.name;
    this.result = null;
    this.refs.caption.textContent = '正在分析图像…';
    this.localMatch = null;
    this.previewDataUrl = '';
    this.refs.warning.textContent = '';
    this.refs.info.textContent = `${file.name}   ·   正在本机处理`;
    this.refs.status.textContent = '正在本机处理，首次加载模型需要几秒…';

    try {
      const displayUrl = await resolveDisplayUrl(this.currentItem);
      const img = await loadImageElement(displayUrl);
      if (token !== this.token) return;
      await this._validateAndMatch(img, displayUrl);
      if (token !== this.token) return;
      // If the demo-atlas fingerprints were still loading when the result was
      // prepared, attach the independent local match as soon as they arrive.
      this.app.ensureAtlasPixels().then(() => {
        if (token !== this.token || this.localMatch || !this.matchVector) return;
        const late = this.app.findLocalMatch(this.matchVector);
        if (!late) return;
        this.localMatch = late;
        if (this.result) {
          this.result = { ...this.result, match: late };
          this._renderSuccess(this.result);
        }
      });
      const engine = await this.app.getEngine((progress) => {
        if (token !== this.token) return;
        if (progress && typeof progress === 'object') {
          if (progress.phase === 'download' && typeof progress.percent === 'number') {
            this.refs.status.textContent = `正在本机加载识别模型… ${progress.percent}%`;
          } else if (typeof progress.message === 'string' && progress.message) {
            this.refs.status.textContent = progress.message;
          }
        } else if (typeof progress === 'number' && progress >= 0 && progress <= 1) {
          this.refs.status.textContent = `正在本机加载识别模型… ${Math.round(progress * 100)}%`;
        } else if (progress && typeof progress.text === 'string') {
          this.refs.status.textContent = progress.text;
        }
      });
      if (token !== this.token) return;
      this.refs.status.textContent = '正在本机提取切片特征并排序候选…';
      const modelInput = await modelInputFor(file);
      if (token !== this.token) return;
      const raw = await engine.predict(modelInput, { mode: this.refs.mode.value, site: this.refs.site.value });
      if (token !== this.token) return;
      if (raw && raw.unsupported) {
        this.result = null;
        this.refs.caption.textContent = '未能识别';
        this.refs.status.textContent = raw.note || '本机网页演示暂未加载该类型的识别模型。';
        this.refs.info.textContent = `${file.name}   ·   暂未生成候选`;
        this.refs.warning.textContent = '';
        this.refs.evidence.replaceChildren();
        if (this.previewUrl) {
          this.viewer.setItem({ id: `recognize-preview:${this.currentItem.id}`, name: this.currentName, url: this.previewUrl, _resolvedUrl: this.previewUrl, builtIn: true });
        }
        return;
      }
      const result = this._normalizeResult(raw);
      this.result = result;
      this._renderSuccess(result);
    } catch (error) {
      if (token !== this.token) return;
      this.refs.caption.textContent = '未能识别';
      this.refs.status.textContent = (error && error.message) ? error.message : '图片未能识别，请换一张清晰的切片图。';
      this.refs.info.textContent = file.name ? `${file.name}   ·   暂未生成识别结果` : '暂未生成识别结果';
      this.viewer.setItem(null);
      this.refs.warning.textContent = '';
    } finally {
      if (token === this.token) {
        this._setBusy(false);
        this.page.querySelector('[data-recognize-action="rerun"]').disabled = !this.currentFile;
        this.page.querySelector('[data-recognize-action="export"]').disabled = !this.result;
      }
    }
  }

  async _validateAndMatch(img, displayUrl) {
    const w = img.naturalWidth;
    const h = img.naturalHeight;
    if (!w || !h) throw new Error('图片无法读取，请换一张清晰的图。');
    if (Math.min(w, h) < 90) throw new Error('图片过小、近空白或缺少可见组织。请换一张清晰的图。');
    const metrics = document.createElement('canvas');
    metrics.width = 160; metrics.height = 160;
    const mctx = metrics.getContext('2d', { willReadFrequently: true });
    mctx.drawImage(img, 0, 0, 160, 160);
    const data = mctx.getImageData(0, 0, 160, 160).data;
    let sum = 0; let sum2 = 0; let white = 0;
    for (let i = 0; i < data.length; i += 4) {
      const v = (data[i] + data[i + 1] + data[i + 2]) / 3;
      sum += v; sum2 += v * v;
      if (data[i] > 244 && data[i + 1] > 244 && data[i + 2] > 244) white += 1;
    }
    const count = data.length / 4;
    const mean = sum / count;
    const std = Math.sqrt(Math.max(0, sum2 / count - mean * mean));
    if (std < 4 || white / count > 0.988) throw new Error('图片过小、近空白或缺少可见组织。请换一张清晰的图。');
    const small = document.createElement('canvas');
    small.width = 32; small.height = 32;
    const sctx = small.getContext('2d', { willReadFrequently: true });
    sctx.drawImage(img, 0, 0, 32, 32);
    const px = sctx.getImageData(0, 0, 32, 32).data;
    const vector = new Uint8Array(32 * 32 * 3);
    for (let i = 0, j = 0; i < px.length; i += 4) {
      vector[j++] = px[i]; vector[j++] = px[i + 1]; vector[j++] = px[i + 2];
    }
    // On a slow network the model can finish before the 11 demo images were
    // preloaded. Wait for the fingerprint index so an exact demo copy still
    // gets its independent "本地原图匹配" banner on the first result.
    this.matchVector = vector;
    await this.app.ensureAtlasPixels(1600);
    this.localMatch = this.app.findLocalMatch(vector);
    // Store a compressed preview for the HTML export.
    try {
      const preview = document.createElement('canvas');
      const scale = Math.min(1, 960 / Math.max(w, h));
      preview.width = Math.max(1, Math.round(w * scale)); preview.height = Math.max(1, Math.round(h * scale));
      preview.getContext('2d').drawImage(img, 0, 0, preview.width, preview.height);
      this.previewDataUrl = preview.toDataURL('image/jpeg', 0.9);
    } catch { this.previewDataUrl = ''; }
    this.previewUrl = displayUrl;
  }

  _normalizeResult(raw) {
    return normalizePrediction(raw, this.book, { mode: this.refs.mode.value, match: this.localMatch || null });
  }

  _renderSuccess(d) {
    const previewItem = { id: `recognize-preview:${this.currentItem.id}`, name: this.currentName, url: this.previewUrl, _resolvedUrl: this.previewUrl, builtIn: true };
    this.viewer.setItem(previewItem);
    this.refs.info.textContent = `${this.currentName}   ·   滚轮缩放`;
    this.refs.caption.textContent = `模型候选  ·  ${d.site || KIND[d.kind]}`;
    const modePart = d.tiles ? `全片缩略图与 ${d.tiles} 个组织区` : (d.kind === 'gross' ? '全图、等比视图与局部' : '全图与 4 个局部视野');
    this.refs.status.textContent = `已完成 · ${KIND[d.kind]}  /  ${d.elapsed.toFixed(2)} 秒  /  ${modePart}`;
    this.refs.list.replaceChildren();
    d.top.forEach((item, index) => {
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'candidate-row';
      button.dataset.index = String(index);
      button.setAttribute('role', 'option');
      button.setAttribute('aria-selected', 'false');
      const num = document.createElement('span');
      num.className = 'cand-idx';
      num.textContent = String(index + 1).padStart(2, '0');
      const name = document.createElement('span');
      name.className = 'cand-name';
      name.textContent = item.name;
      button.title = `该类别有 ${item.groups ?? 0} 个训练来源组`;
      button.append(num, name);
      li.appendChild(button);
      this.refs.list.appendChild(li);
    });
    if (d.match) {
      this.refs.match.hidden = false;
      this.refs.match.textContent = matchLabel(d.match);
      this.refs.match.title = '按图像内容匹配公开示例图谱题签，独立于右侧模型候选。点击核对原图。';
    } else {
      this.refs.match.hidden = true;
    }
    // Original special case: trusted gross course-image match shows its evidence first.
    if (d.match && d.kind === 'gross' && d.match.kind === 'gross' && !(d.match.note || '').includes('需核对')) {
      this.selected = -1;
      this.refs.warning.textContent = (d.match.id !== d.top[0].id ? '模型首选与课程题签不同。' : '') + '下方为匹配原题的依据。点选上方候选可切换。';
      this._paintCandidateSelection();
      renderEvidence(this.refs.evidence, { card: this.book[d.match.id], kind: 'gross', title: `课程题签  ·  ${d.match.name}` });
      this._updateLookup(-1);
    } else {
      this._selectCandidate(0, { initial: true });
    }
  }

  _paintCandidateSelection() {
    for (const button of this.refs.list.querySelectorAll('button[data-index]')) {
      const active = Number(button.dataset.index) === this.selected;
      button.classList.toggle('is-selected', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
      button.tabIndex = active ? 0 : -1;
    }
  }

  _selectCandidate(index, { focus = false, initial = false } = {}) {
    const d = this.result;
    if (!d || index < 0 || index >= d.top.length) return;
    this.selected = index;
    this._paintCandidateSelection();
    if (focus) this.refs.list.querySelector(`button[data-index="${index}"]`)?.focus({ preventScroll: true });
    const item = d.top[index];
    this.refs.warning.textContent = d.note;
    renderEvidence(this.refs.evidence, { card: this.book[item.id], kind: d.kind, title: d.match ? `模型候选  ·  ${item.name}` : '' });
    this._updateLookup(index);
    if (!initial && focus) this.refs.list.querySelector(`button[data-index="${index}"]`)?.scrollIntoView({ block: 'nearest' });
  }

  _updateLookup(index) {
    const d = this.result;
    const lookup = this.refs.lookup;
    if (!d) { lookup.disabled = true; return; }
    if (index < 0) {
      const ref = d.match;
      const ok = ref && this.atlasIndex.pages[ref.kind]?.by.has(ref.id);
      lookup.disabled = !ok;
      lookup.textContent = ok ? '核对课程原图' : '此类没有同类型本地例图';
      return;
    }
    const id = d.top[index]?.id;
    const ok = Boolean(id) && (this.atlasIndex.pages[d.kind]?.by.has(id));
    lookup.disabled = !ok;
    lookup.textContent = ok ? '对照本地考试图' : '此类没有同类型本地例图';
  }

  matchJump() {
    if (!this.result?.match) return;
    const ref = this.result.match;
    this.atlasIndex.jump(ref.kind, ref.id, ref.i);
  }

  lookup() {
    if (!this.result || this.refs.lookup.disabled) return;
    if (this.selected < 0 && this.result.match) {
      this.matchJump();
      return;
    }
    const item = this.result.top[this.selected];
    if (!item) return;
    this.atlasIndex.jump(this.result.kind, item.id, null);
  }

  rerun() {
    if (!this.currentFile || this.busy) return;
    this.start([this.currentFile]);
  }

  inspect(file, mode = 'auto', site = '') {
    if (!file) return;
    if (mode) this.refs.mode.value = mode;
    this._syncMode();
    if (site && this.refs.mode.value === 'gross') this.refs.site.value = site;
    this.start([file]);
  }

  exportReport() {
    const d = this.result;
    if (!d) return;
    const out = [];
    out.push('<meta charset="utf-8"><title>PathoNova 病理复习记录</title>');
    out.push('<style>body{font:16px/1.7 "Microsoft YaHei",sans-serif;max-width:860px;margin:32px auto;padding:0 18px;color:#1d2948}h1,h2{color:#444da5}li{margin:3px 0}.muted{color:#62708b;font-size:13px}</style>');
    out.push(`<h1>PathoNova · 病理复习记录 · ${escapeHtml(KIND[d.kind])}</h1>`);
    out.push(`<p>仅供课程复习，不能用于临床诊断。${escapeHtml(d.note)}</p>`);
    if (this.previewDataUrl) out.push(`<img style="max-width:100%;max-height:520px;border-radius:10px" src="${this.previewDataUrl}" alt="待识别图像">`);
    if (d.match) {
      out.push(`<h2>课程原图匹配 · ${escapeHtml(matchLabel(d.match).replace(/ ›$/, ''))}</h2>`);
      const card = this.book[d.match.id];
      if (card) {
        const points = card[d.match.kind] || [];
        out.push(`<ul>${points.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ul>`);
        if (card[`${d.match.kind}_pages`]) out.push(`<p>《病理学》第10版，第 ${escapeHtml(card[`${d.match.kind}_pages`])} 页</p>`);
      }
      out.push('<p>以下模型候选独立排序，可能与原题不同。</p>');
    }
    d.top.forEach((item, index) => {
      const card = this.book[item.id];
      out.push(`<h2>${index + 1}. ${escapeHtml(item.name)}</h2>`);
      if (card) {
        const points = card[d.kind] || [];
        if (points.length) out.push(`<ul>${points.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ul>`);
        if (card[`${d.kind}_pages`]) out.push(`<p class="muted">《病理学》第10版，第 ${escapeHtml(card[`${d.kind}_pages`])} 页</p>`);
        if (card[`${d.kind}_note`]) out.push(`<p class="muted">${escapeHtml(card[`${d.kind}_note`])}</p>`);
      }
    });
    const blob = new Blob([out.join('')], { type: 'text/html;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'PathoNova-病理复习记录.html';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    this.refs.status.textContent = '已导出 HTML 报告（仅含本次图像与候选要点，保存在你的设备上）。';
  }

  onShow() {
    this._syncMode();
  }
}
