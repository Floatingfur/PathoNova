import { ImageViewer } from './viewer.js';
import {
  ACCEPT_LABEL,
  collectDroppedFiles,
  disposeItem,
  fileListFromInput,
  isSupportedName,
  localFileKey,
  makeDemoItem,
  makeLocalItem,
  sortFolderFiles
} from './files.js';

const KIND_META = {
  gross: {
    label: '大体标本',
    kicker: '大体相册 · GROSS ALBUM',
    lead: '把大体标本照片放在这里，按文件名筛选、放大或回忆病变。',
    listAria: '大体标本图片列表'
  },
  micro: {
    label: '病理切片',
    kicker: '切片相册 · MICRO ALBUM',
    lead: '把镜下图片放在这里；与大体相册相互独立，互不混入。',
    listAria: '病理切片图片列表'
  }
};

const pad2 = (n) => String(n).padStart(2, '0');
const pad3 = (n) => String(n).padStart(3, '0');

export class Album {
  constructor({
    kind,
    route,
    pageId,
    manifest,
    template,
    pagesRoot,
    sound = null,
    onNotify = () => {},
    onUpdate = () => {}
  }) {
    this.kind = kind;
    this.route = route;
    this.manifest = manifest;
    this.sound = sound;
    this.onNotify = onNotify;
    this.onUpdate = onUpdate;
    this.meta = KIND_META[kind];

    const fragment = template.content.cloneNode(true);
    this.page = fragment.querySelector('.album-page');
    this.page.id = pageId;
    this.page.dataset.page = route;
    this.page.dataset.kind = kind;
    this.page.setAttribute('aria-labelledby', `album-heading-${kind}`);
    pagesRoot.appendChild(fragment);
    // Re-query the live element after the fragment has been inserted.
    this.page = document.getElementById(pageId);
    this.refs = this._collectRefs();
    this._fillStaticCopy();

    this.items = [];
    this.visible = [];
    this.selectedId = null;
    this.query = '';
    this.testing = false;
    this.blind = false;
    this._shownId = null;
    this._dragDepth = 0;

    this.viewer = new ImageViewer(this.refs.viewer, {
      metaEl: this.refs.meta,
      emptyEl: this.refs.empty,
      onStateChange: (detail) => {
        if (this.page.classList.contains('is-active') || this.page.hidden === false) this._syncUI();
        // During a hidden page's initial setItem(null), state stays empty; still cheap.
        void detail;
      },
      onEmptyActivate: () => this.refs.inputImages.click()
    });
    this._bind();
    this.viewer.setItem(null);
    this._refreshVisible();
    this._renderSidebar();
    this._syncUI();
    this.onUpdate();
  }

  _collectRefs() {
    const q = (selector) => this.page.querySelector(selector);
    return {
      heading: q('.album-heading'),
      kicker: q('.album-kicker'),
      lead: q('.album-lead'),
      count: q('[data-count]'),
      searchBox: q('[data-search-box]'),
      search: q('[data-search]'),
      searchClear: q('[data-search-clear]'),
      testingBanner: q('[data-testing-banner]'),
      list: q('[data-list]'),
      listEmpty: q('[data-list-empty]'),
      resetFilter: q('[data-action="reset-filter"]'),
      clearAll: q('[data-action="clear-all"]'),
      inputImages: q('[data-input-images]'),
      inputFolder: q('[data-input-folder]'),
      viewer: q('[data-viewer]'),
      meta: q('[data-viewer-meta]'),
      empty: q('[data-viewer-empty]'),
      emptyMessage: q('[data-empty-message]'),
      emptyDetail: q('[data-empty-detail]'),
      emptyPick: q('[data-empty-pick]'),
      emptySamples: q('[data-empty-samples]'),
      emptyReset: q('[data-empty-reset]'),
      position: q('[data-position]'),
      randomQuiz: q('[data-action="random-quiz"]'),
      reveal: q('[data-reveal]'),
      title: q('[data-title]'),
      titleEyebrow: q('[data-title-eyebrow]'),
      prev: q('[data-action="prev"]'),
      next: q('[data-action="next"]')
    };
  }

  _fillStaticCopy() {
    this.refs.heading.textContent = this.meta.label;
    this.refs.heading.id = `album-heading-${this.kind}`;
    this.refs.kicker.textContent = this.meta.kicker;
    this.refs.lead.textContent = this.meta.lead;
    this.refs.list.setAttribute('aria-label', this.meta.listAria);
    this.refs.list.removeAttribute('role');
    this.refs.searchBox.dataset.searchBox = '';
    this.refs.emptyDetail.textContent = `支持 ${ACCEPT_LABEL}`;
    this.refs.meta.textContent = `支持 ${ACCEPT_LABEL}`;
  }

  _bind() {
    this.page.addEventListener('click', (event) => this._onClick(event));
    this.refs.search.addEventListener('input', () => {
      this.query = this.refs.search.value;
      this._applyFilter({ fromSearch: true });
    });
    this.refs.search.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        if (this.query) {
          event.preventDefault();
          event.stopPropagation();
          this.query = '';
          this.refs.search.value = '';
          this._applyFilter();
        }
      }
    });
    this.refs.searchClear.addEventListener('click', () => {
      this.query = '';
      this.refs.search.value = '';
      this._applyFilter();
      this.refs.search.focus();
    });

    this.refs.inputImages.addEventListener('change', () => {
      const files = fileListFromInput(this.refs.inputImages);
      if (files.length) this.addFiles(files);
    });
    this.refs.inputFolder.addEventListener('change', () => {
      const files = sortFolderFiles(fileListFromInput(this.refs.inputFolder));
      if (files.length) this.addFiles(files);
      else this.onNotify('这个文件夹里没有可读取的图片。');
    });

    this.refs.list.addEventListener('keydown', (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      const keys = ['ArrowDown', 'ArrowUp', 'Home', 'End'];
      if (!keys.includes(event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      if (!this.visible.length) return;
      const index = Math.max(0, this.visible.findIndex((item) => item.id === this.selectedId));
      let target = index;
      if (event.key === 'ArrowDown') target = (index + 1) % this.visible.length;
      else if (event.key === 'ArrowUp') target = (index - 1 + this.visible.length) % this.visible.length;
      else if (event.key === 'Home') target = 0;
      else if (event.key === 'End') target = this.visible.length - 1;
      this.selectId(this.visible[target].id, { focusList: true });
    });

    // Drag & drop anywhere on the album page.
    this.page.addEventListener('dragenter', (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      this._dragDepth += 1;
      this.page.classList.add('is-dragover');
    });
    this.page.addEventListener('dragover', (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
      this.page.classList.add('is-dragover');
    });
    this.page.addEventListener('dragleave', (event) => {
      if (!this._hasFiles(event)) return;
      this._dragDepth = Math.max(0, this._dragDepth - 1);
      if (!this._dragDepth) this.page.classList.remove('is-dragover');
    });
    this.page.addEventListener('drop', async (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      event.stopPropagation();
      this._dragDepth = 0;
      this.page.classList.remove('is-dragover');
      try {
        const files = await collectDroppedFiles(event.dataTransfer);
        if (!files.length) {
          this.onNotify('没有找到可读取的图片文件。');
          return;
        }
        this.addFiles(files);
      } catch {
        this.onNotify('读取拖入的内容失败，请改用「选择图片」或「选择文件夹」。');
      }
    });
  }

  _hasFiles(event) {
    const types = event.dataTransfer && event.dataTransfer.types;
    if (!types) return false;
    return Array.from(types).includes('Files');
  }

  _onClick(event) {
    const button = event.target.closest('[data-action]');
    if (!button || !this.page.contains(button)) return;
    const action = button.dataset.action;
    if (button.disabled) return;
    if (action === 'pick-images') {
      this.refs.inputImages.click();
    } else if (action === 'pick-folder') {
      this.refs.inputFolder.click();
    } else if (action === 'random-quiz') {
      this.sound?.play('tap');
      this.randomQuiz();
    } else if (action === 'toggle-answer') {
      this.toggleAnswer();
    } else if (action === 'prev') {
      this.move(-1);
    } else if (action === 'next') {
      this.move(1);
    } else if (action === 'reset-filter') {
      this.resetFilter();
    } else if (action === 'clear-all') {
      this.clearAll();
    } else if (action === 'load-samples') {
      this.loadDemos();
    }
  }

  _refreshVisible() {
    if (this.testing) {
      this.visible = this.items.slice();
      return;
    }
    const needle = this.query.trim().toLocaleLowerCase();
    this.visible = needle
      ? this.items.filter((item) => item.name.toLocaleLowerCase().includes(needle))
      : this.items.slice();
  }

  _current() {
    if (!this.selectedId) return null;
    return this.visible.find((item) => item.id === this.selectedId) || null;
  }

  _ensureSelection() {
    if (this.selectedId && this.visible.some((item) => item.id === this.selectedId)) return;
    this.selectedId = this.visible.length ? this.visible[0].id : null;
  }

  _renderSidebar({ focusList = false } = {}) {
    const refs = this.refs;
    const q = this.query.trim();
    refs.count.textContent = (!this.testing && q)
      ? `${this.visible.length} / ${this.items.length} 张`
      : `${this.items.length} 张`;
    refs.list.replaceChildren();
    refs.listEmpty.hidden = this.visible.length > 0;
    refs.listEmpty.textContent = this.testing
      ? '正在等待图片'
      : (this.items.length && !this.visible.length ? '没有匹配的文件名' : '这个相册还没有图片');
    const fragment = document.createDocumentFragment();
    let activeButton = null;
    this.visible.forEach((item, index) => {
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'file-row';
      button.dataset.id = item.id;
      const active = item.id === this.selectedId;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-current', active ? 'true' : 'false');
      button.tabIndex = active ? 0 : -1;
      const order = document.createElement('span');
      order.className = 'file-order';
      order.textContent = this.testing ? pad3(index + 1) : pad2(index + 1);
      const name = document.createElement('span');
      name.className = 'file-name';
      const mark = document.createElement('span');
      mark.className = 'file-mark';
      mark.setAttribute('aria-hidden', 'true');
      if (this.testing) {
        name.textContent = `图片 ${pad3(index + 1)}`;
        button.setAttribute('aria-label', `第 ${index + 1} 张图片，文件名已隐藏`);
      } else {
        name.textContent = item.name;
        button.title = item.name;
        button.setAttribute('aria-label', `查看：${item.name}`);
      }
      button.append(order, name, mark);
      li.appendChild(button);
      fragment.appendChild(li);
      if (active) activeButton = button;
    });
    refs.list.appendChild(fragment);
    this._activeRow = activeButton;
    if (activeButton) {
      // Only the list itself scrolls; avoid moving the outer page.
      const listRect = refs.list.getBoundingClientRect();
      const rowRect = activeButton.getBoundingClientRect();
      if (rowRect.top < listRect.top) refs.list.scrollTop -= (listRect.top - rowRect.top + 4);
      else if (rowRect.bottom > listRect.bottom) refs.list.scrollTop += (rowRect.bottom - listRect.bottom + 4);
    }
    if (focusList && activeButton) activeButton.focus({ preventScroll: true });
  }

  _showSelection({ reload = false } = {}) {
    this._ensureSelection();
    this.blind = this.testing;
    const current = this._current();
    if (!current) {
      this._shownId = null;
      if (this.viewer.item !== null || this.viewer.state !== 'empty') this.viewer.setItem(null);
    } else if (reload || this._shownId !== current.id) {
      this._shownId = current.id;
      this.viewer.setItem(current);
    }
    this._syncUI();
  }

  _syncUI() {
    const refs = this.refs;
    const current = this._current();
    const index = current ? this.visible.findIndex((item) => item.id === current.id) : -1;
    const hasItems = this.items.length > 0;
    const hasCurrent = Boolean(current);

    refs.searchBox.hidden = this.testing;
    refs.testingBanner.hidden = !this.testing;
    refs.searchClear.hidden = !this.query;
    refs.resetFilter.textContent = this.testing ? '结束自测' : '清空筛选';
    refs.clearAll.disabled = !hasItems;
    refs.randomQuiz.disabled = !hasItems;
    refs.reveal.disabled = !hasCurrent;
    refs.prev.disabled = this.visible.length <= 1;
    refs.next.disabled = this.visible.length <= 1;

    if (this.testing) {
      refs.position.textContent = this.visible.length
        ? `自测 · ${Math.max(0, index + 1)} / ${this.visible.length}`
        : '自测';
    } else {
      refs.position.textContent = this.visible.length
        ? `浏览 · ${Math.max(0, index + 1)} / ${this.visible.length}`
        : '浏览';
    }

    let title = '选择图片开始浏览';
    let eyebrow = '文件名';
    let prompt = false;
    let revealText = '显示文件名';
    if (this.testing) {
      if (!hasCurrent) {
        title = hasItems && !this.visible.length ? '没有符合条件的图片' : '先添加图片，再回忆病名';
        eyebrow = '自测';
        prompt = true;
      } else if (this.blind) {
        title = '想好答案后，查看文件名';
        eyebrow = '看图自测';
        prompt = true;
      } else {
        title = current.name;
        eyebrow = '答案 · 文件名';
        revealText = '遮住文件名';
      }
    } else if (hasCurrent) {
      title = current.name;
      eyebrow = `${this.meta.label} · 文件名`;
      revealText = '遮住文件名';
    } else if (hasItems && this.query.trim()) {
      title = '没有符合条件的图片';
      eyebrow = this.meta.label;
    } else {
      eyebrow = this.meta.label;
    }
    refs.title.textContent = title;
    refs.title.classList.toggle('is-prompt', prompt);
    refs.titleEyebrow.textContent = eyebrow;
    refs.reveal.textContent = revealText;
    if (this.viewer && this.viewer.img) {
      this.viewer.img.alt = hasCurrent
        ? (this.testing && this.blind ? '自测图片，文件名已隐藏' : `图片：${current.name}`)
        : '';
    }

    // Empty-state copy and actions.
    let emptyMode = 'items';
    if (!hasItems) {
      emptyMode = this.testing ? 'testing-empty' : 'no-items';
      refs.emptyMessage.textContent = this.testing
        ? '先添加图片，再回忆每张图的病名'
        : '点击打开图片，或拖入图片和文件夹';
      refs.emptyDetail.textContent = this.testing
        ? '添加自己的图片，或载入公开许可的示例图'
        : `支持 ${ACCEPT_LABEL}；图片只在本机打开`;
    } else if (!hasCurrent) {
      emptyMode = 'no-results';
      refs.emptyMessage.textContent = '未找到匹配图片';
      refs.emptyDetail.textContent = '换个关键词，或清空筛选后再看看';
    }
    refs.emptyPick.hidden = !(emptyMode === 'no-items' || emptyMode === 'testing-empty');
    refs.emptySamples.hidden = !(emptyMode === 'no-items' || emptyMode === 'testing-empty');
    refs.emptyReset.hidden = emptyMode !== 'no-results';
  }

  _applyFilter({ fromSearch = false } = {}) {
    if (this.testing) return;
    this._refreshVisible();
    const previousShown = this._shownId;
    this._ensureSelection();
    this._renderSidebar();
    if (this.selectedId !== previousShown) this._showSelection();
    else this._syncUI();
    void fromSearch;
  }

  _select(id, { focusList = false, reload = false } = {}) {
    this.selectedId = id;
    this.blind = this.testing;
    this._renderSidebar({ focusList });
    this._showSelection({ reload });
  }

  selectId(id, { focusList = false } = {}) {
    if (id === this.selectedId) return;
    this._select(id, { focusList });
  }

  move(step) {
    if (this.visible.length <= 1) return;
    const currentIndex = this.visible.findIndex((item) => item.id === this.selectedId);
    const base = currentIndex < 0 ? 0 : currentIndex;
    const target = this.visible[(base + step + this.visible.length) % this.visible.length];
    if (target) this._select(target.id);
  }

  toggleAnswer() {
    if (!this._current()) return;
    this.sound?.play('tap');
    if (!this.testing) {
      this.testing = true;
      this.blind = true;
      this.query = '';
      this.refs.search.value = '';
      this._refreshVisible();
      this._renderSidebar();
      this._syncUI();
      return;
    }
    this.blind = !this.blind;
    this._syncUI();
  }

  enterQuiz() {
    this.randomQuiz();
  }

  randomQuiz() {
    if (!this.items.length) {
      this.testing = true;
      this.blind = true;
      this.query = '';
      this.refs.search.value = '';
      this._refreshVisible();
      this.selectedId = null;
      this._renderSidebar();
      this._showSelection();
      return;
    }
    this.testing = true;
    this.blind = true;
    this.query = '';
    this.refs.search.value = '';
    this._refreshVisible();
    let pool = this.visible;
    if (pool.length > 1) {
      const choices = pool.filter((item) => item.id !== this.selectedId);
      if (choices.length) pool = choices;
    }
    const pick = pool[Math.floor(Math.random() * pool.length)] || pool[0];
    this.selectedId = pick.id;
    this._renderSidebar();
    this._showSelection();
  }

  resetFilter() {
    if (this.testing) {
      this.testing = false;
      this.blind = false;
      this.query = '';
      this.refs.search.value = '';
      const previousShown = this._shownId;
      this._refreshVisible();
      this._ensureSelection();
      this._renderSidebar();
      if (this.selectedId !== previousShown) this._showSelection();
      else this._syncUI();
      return;
    }
    if (!this.query && !this.refs.search.value) return;
    this.query = '';
    this.refs.search.value = '';
    this._applyFilter();
  }

  _addItems(newItems) {
    if (!newItems.length) return false;
    this.items.push(...newItems);
    this.query = '';
    this.refs.search.value = '';
    this._refreshVisible();
    if (this.testing) {
      const pick = newItems[Math.floor(Math.random() * newItems.length)];
      this.selectedId = pick.id;
    } else {
      this.selectedId = newItems[0].id;
    }
    this._renderSidebar();
    this._showSelection();
    this.onUpdate();
    return true;
  }

  loadDemos({ quiet = false } = {}) {
    const existing = new Set(this.items.map((item) => item.id));
    const additions = (this.manifest || [])
      .filter((entry) => entry.kind === this.kind)
      .map(makeDemoItem)
      .filter((item) => !existing.has(item.id));
    if (!additions.length) {
      if (!quiet) this.onNotify('示例图片已经在这个相册里了。');
      return false;
    }
    this._addItems(additions);
    if (!quiet) this.onNotify(`已载入 ${additions.length} 张公开许可示例图 · 仅在本机显示`);
    return true;
  }

  addFiles(files) {
    const supported = files.filter((file) => isSupportedName(file.name));
    if (!supported.length) {
      this.onNotify(`没有找到支持的图片（${ACCEPT_LABEL}）。`);
      return 0;
    }
    const seen = new Set(this.items.map((item) => item.key || item.id));
    const additions = [];
    let duplicates = 0;
    let skippedLarge = 0;
    for (const file of supported) {
      const key = localFileKey(file);
      if (seen.has(key)) {
        duplicates += 1;
        continue;
      }
      // Keep a generous guard against accidentally loading multi-GB files.
      if (file.size > 400 * 1024 * 1024) {
        skippedLarge += 1;
        continue;
      }
      seen.add(key);
      const item = makeLocalItem(file, { forAlbum: true });
      additions.push(item);
    }
    if (!additions.length) {
      let message = '没有新增图片';
      if (duplicates) message += '，所选图片已在列表中';
      if (skippedLarge) message += '，有文件超过 400 MB';
      this.onNotify(`${message}。`);
      return 0;
    }
    this._addItems(additions);
    let message = `已添加 ${additions.length} 张图片 · 仅在本机打开，不会上传`;
    if (duplicates) message += `（跳过 ${duplicates} 张重复图片）`;
    if (skippedLarge) message += `（${skippedLarge} 个文件超过 400 MB，未添加）`;
    this.onNotify(message);
    return additions.length;
  }

  clearAll() {
    if (!this.items.length) return;
    this.viewer.setItem(null);
    this._shownId = null;
    for (const item of this.items) disposeItem(item);
    this.items = [];
    this.visible = [];
    this.selectedId = null;
    this.query = '';
    this.refs.search.value = '';
    this.testing = false;
    this.blind = false;
    this._renderSidebar();
    this._syncUI();
    this.onUpdate();
    this.onNotify('列表已清空，原文件保留在你的设备上。');
  }

  show() {
    this._syncUI();
  }
}
