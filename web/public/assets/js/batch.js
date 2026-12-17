import {
  ACCEPT_LABEL, collectDroppedFiles, fileListFromInput, isSupportedName, modelInputFor, sortFolderFiles
} from './files.js';
import { normalizePrediction } from './recognize.js';

const KIND_LABEL = { micro: '切片', gross: '大体标本' };
const BATCH_SITES = ['心脏', '肺及气管', '肝胆', '胃', '食管', '肠及阑尾', '肾及尿路', '脑及脑膜', '脾及淋巴', '甲状腺', '子宫及胎盘', '卵巢', '乳腺及外生殖器', '皮肤及软组织', '骨'];

function matchName(match) {
  if (!match) return '';
  const suffix = (match.note || '').includes('需核对') ? ' · 待核对' : '';
  return `${match.geometry ? '疑似同图 · ' : ''}${match.name}${suffix}`;
}

export class BatchPage {
  constructor(app, { book, atlasIndex }) {
    this.app = app;
    this.book = book;
    this.atlasIndex = atlasIndex;
    this.page = document.getElementById('page-batch');
    this.refs = {
      mode: this.page.querySelector('[data-batch-mode]'),
      site: this.page.querySelector('[data-batch-site]'),
      status: this.page.querySelector('[data-batch-status]'),
      body: this.page.querySelector('[data-batch-body]'),
      files: document.getElementById('batch-files'),
      folder: document.getElementById('batch-folder'),
      pick: this.page.querySelector('[data-batch-action="pick"]'),
      folderBtn: this.page.querySelector('[data-batch-action="folder"]'),
      clear: this.page.querySelector('[data-batch-action="clear"]'),
      stop: this.page.querySelector('[data-batch-action="stop"]'),
      export: this.page.querySelector('[data-batch-action="export"]')
    };
    this.initialStatus = this.refs.status.textContent;
    this.items = [];
    this.results = new Map();
    this.busy = false;
    this.stopRequested = false;
    this._dragDepth = 0;
    this._buildSiteOptions();
    this._bind();
    this._syncMode();
    this._syncControls();
  }

  _buildSiteOptions() {
    this.refs.site.replaceChildren();
    const first = document.createElement('option');
    first.value = ''; first.textContent = '全部部位';
    this.refs.site.appendChild(first);
    for (const label of BATCH_SITES) {
      const opt = document.createElement('option');
      opt.value = label; opt.textContent = label;
      this.refs.site.appendChild(opt);
    }
  }

  _bind() {
    const refs = this.refs;
    this.page.addEventListener('click', (event) => {
      const button = event.target.closest('[data-batch-action]');
      if (!button || button.disabled || !this.page.contains(button)) return;
      const action = button.dataset.batchAction;
      if (action === 'pick') refs.files.click();
      else if (action === 'folder') refs.folder.click();
      else if (action === 'clear') this.clear();
      else if (action === 'stop') this.stop();
      else if (action === 'export') this.exportCsv();
    });
    refs.mode.addEventListener('change', () => {
      this._syncMode();
      this.app.sound?.play('tap');
    });
    refs.files.addEventListener('change', () => {
      const files = fileListFromInput(refs.files);
      if (files.length) this.enqueue(files);
    });
    refs.folder.addEventListener('change', () => {
      const files = sortFolderFiles(fileListFromInput(refs.folder));
      if (files.length) this.enqueue(files);
      else this.app.notify('这个文件夹里没有可读取的图片。');
    });
    refs.body.addEventListener('dblclick', (event) => {
      const tr = event.target.closest('tr[data-index]');
      if (!tr || this.busy) return;
      const item = this.items[Number(tr.dataset.index)];
      if (!item) return;
      this.app.inspectBatchItem(item, refs.mode.value, refs.site.value);
    });
    refs.body.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter') return;
      const tr = event.target.closest('tr[data-index]');
      if (!tr || this.busy) return;
      const item = this.items[Number(tr.dataset.index)];
      if (item) this.app.inspectBatchItem(item, refs.mode.value, refs.site.value);
    });
    this._bindDropZone();
  }

  _bindDropZone() {
    const p = this.page;
    const hasFiles = (event) => Boolean(event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files'));
    p.addEventListener('dragenter', (event) => {
      if (!hasFiles(event) || this.busy) return;
      event.preventDefault(); this._dragDepth += 1; p.classList.add('is-dragover');
    });
    p.addEventListener('dragover', (event) => {
      if (!hasFiles(event) || this.busy) return;
      event.preventDefault(); event.stopPropagation();
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
      p.classList.add('is-dragover');
    });
    p.addEventListener('dragleave', (event) => {
      if (!hasFiles(event)) return;
      this._dragDepth = Math.max(0, this._dragDepth - 1);
      if (!this._dragDepth) p.classList.remove('is-dragover');
    });
    p.addEventListener('drop', async (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault(); event.stopPropagation();
      this._dragDepth = 0; p.classList.remove('is-dragover');
      if (this.busy) return;
      try {
        const files = await collectDroppedFiles(event.dataTransfer);
        if (!files.length) { this.app.notify('没有找到可读取的图片文件。'); return; }
        this.enqueue(files);
      } catch { this.app.notify('读取拖入的内容失败，请改用按钮选择。'); }
    });
  }

  _syncMode() {
    const gross = this.refs.mode.value === 'gross';
    this.refs.site.hidden = !gross;
    if (!gross) this.refs.site.value = '';
  }

  _syncControls() {
    const busy = this.busy;
    this.refs.mode.disabled = busy;
    this.refs.site.disabled = busy;
    this.refs.pick.disabled = busy;
    this.refs.folderBtn.disabled = busy;
    this.refs.clear.disabled = busy || this.items.length === 0;
    this.refs.stop.disabled = !busy;
    this.refs.export.disabled = busy || this.results.size === 0;
  }

  enqueue(files) {
    if (this.busy) return;
    const supported = files.filter((file) => isSupportedName(file.name));
    if (!supported.length) {
      this.app.notify(`没有找到支持的图片（${ACCEPT_LABEL}）。`);
      return;
    }
    const start = this.items.length;
    supported.forEach((file) => {
      const item = { file, name: file.name, result: null, error: null, stopped: false, index: this.items.length };
      this.items.push(item);
      this._appendRow(item);
    });
    this._syncControls();
    this._run(start);
  }

  _appendRow(item) {
    const tr = document.createElement('tr');
    tr.dataset.index = String(item.index);
    tr.tabIndex = 0;
    tr.setAttribute('aria-label', `第 ${item.index + 1} 行，${item.name}；双击查看详情`);
    const cells = [];
    for (let i = 0; i < 7; i += 1) {
      const td = document.createElement('td');
      if (i === 0) { td.textContent = String(item.index + 1); td.className = 'batch-num-cell'; }
      else if (i === 1) td.textContent = item.name;
      else if (i === 4) { td.textContent = '等待识别'; td.className = 'cell-pending'; }
      cells.push(td);
      tr.appendChild(td);
    }
    tr._cells = cells;
    this.refs.body.appendChild(tr);
  }

  _setRow(item, values, classMap = {}) {
    const tr = this.refs.body.querySelector(`tr[data-index="${item.index}"]`);
    if (!tr) return;
    values.forEach((value, i) => {
      const td = tr.children[i];
      td.textContent = value;
      td.className = classMap[i] || '';
    });
  }

  _errorMessage(error) {
    return (error && error.message) ? error.message : '图片未能识别，请换一张清晰的切片图。';
  }

  async _run(start) {
    this.busy = true;
    this.stopRequested = false;
    this._syncControls();
    this.refs.export.disabled = true;
    this.refs.status.textContent = '正在本机处理，首次加载模型需要几秒…';
    const mode = this.refs.mode.value;
    const site = this.refs.site.value;
    const pendingItems = this.items.slice(start);
    let done = 0;
    try {
      const engine = await this.app.getEngine((progress) => {
        if (progress && typeof progress === 'object') {
          if (progress.phase === 'download' && typeof progress.percent === 'number') this.refs.status.textContent = `正在本机加载识别模型… ${progress.percent}%`;
          else if (typeof progress.message === 'string' && progress.message) this.refs.status.textContent = progress.message;
        } else if (typeof progress === 'number') this.refs.status.textContent = `正在本机加载识别模型… ${Math.round(progress * 100)}%`;
      });
      for (let i = 0; i < pendingItems.length; i += 1) {
        const item = pendingItems[i];
        if (this.stopRequested) {
        item.stopped = true;
          this._setRow(item, [String(item.index + 1), item.name, '', '', '已停止', '', ''], { 4: 'cell-pending' });
          continue;
        }
        this.refs.status.textContent = `正在本机识别第 ${i + 1} / ${pendingItems.length} 张…`;
        try {
          const [raw, match] = await Promise.all([
            modelInputFor(item.file).then((modelInput) => engine.predict(modelInput, { mode, site })),
            this.app.matchFile(item.file)
          ]);
          if (raw && raw.unsupported) throw new Error(raw.note || '本机网页演示暂未加载该类型的识别模型。');
          const result = normalizePrediction(raw, this.book, { mode, match });
          this.results.set(item.index, { result, name: item.name });
          item.result = result;
          const values = [
            String(item.index + 1),
            item.name,
            KIND_LABEL[result.kind],
            matchName(match) || '—',
            result.top[0]?.name || '',
            result.top.slice(1, 3).map((x) => x.name).join('、'),
            result.note
          ];
          this._setRow(item, values);
          done += 1;
        } catch (error) {
          item.error = this._errorMessage(error);
          this.results.set(item.index, { error: item.error, name: item.name });
          this._setRow(item, [String(item.index + 1), item.name, '—', '', '识别失败', '', item.error], { 4: 'cell-error', 6: 'cell-error' });
        }
      }
    } catch (error) {
      // Engine/model loading failed: mark every unprocessed row as failed.
      for (const item of pendingItems) {
        if (item.result || item.error || item.stopped) continue;
        item.error = this._errorMessage(error);
        this.results.set(item.index, { error: item.error, name: item.name });
        this._setRow(item, [String(item.index + 1), item.name, '—', '', '识别失败', '', item.error], { 4: 'cell-error', 6: 'cell-error' });
      }
    } finally {
      this.busy = false;
      this.stopRequested = false;
      const failed = pendingItems.filter((item) => item.error || item.stopped).length;
      const ok = pendingItems.length - failed;
      this.refs.status.textContent = `完成 ${ok} 张，失败或停止 ${failed} 张。`;
      this._syncControls();
      this.refs.export.disabled = this.results.size === 0;
    }
  }

  stop() {
    if (!this.busy) return;
    this.stopRequested = true;
    this.refs.stop.disabled = true;
    this.refs.status.textContent = '正在停止，当前图片完成后结束…';
  }

  clear() {
    if (this.busy) return;
    this.items = [];
    this.results = new Map();
    this.refs.body.replaceChildren();
    this.refs.status.textContent = '添加图片后自动开始识别。';
    this._syncControls();
  }

  exportCsv() {
    if (!this.items.length || this.busy) return;
    const rows = [['文件', '类型', '课程原图匹配', '模型候选1', '模型候选2', '模型候选3', '复核提示']];
    const safeName = (name) => (/^[=+\-@]/.test(name) ? `'${name}` : name);
    for (const item of this.items) {
      const record = this.results.get(item.index);
      if (!record) {
        rows.push([safeName(item.name), '', '', '', '', '', item.stopped ? '已停止' : '未处理']);
      } else if (record.error) {
        rows.push([safeName(item.name), '', '', '', '', '', record.error]);
      } else {
        const d = record.result;
        const top = d.top.slice(0, 3).map((x) => x.name);
        while (top.length < 3) top.push('');
        rows.push([safeName(item.name), KIND_LABEL[d.kind], matchName(d.match), ...top, d.note]);
      }
    }
    const csv = rows.map((row) => row.map((cell) => {
      const value = String(cell ?? '');
      return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
    }).join(',')).join('\r\n') + '\r\n';
    const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = '病理复习记录.csv';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    this.refs.status.textContent = '已导出 CSV 复习记录（保存在你的设备上）。';
  }

  onShow() {
    this._syncMode();
    this._syncControls();
  }
}
