import { SoundBank } from './sound.js';
import { SkyRenderer } from './sky.js';
import { ImageViewer } from './viewer.js';
import { Album } from './album.js';
import {
  ACCEPT_LABEL,
  collectDroppedFiles,
  disposeItem,
  fileListFromInput,
  isSupportedName,
  makeDemoItem,
  makeLocalItem
} from './files.js';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const STAR_ROUTES = [
  '#/gross', '#/micro', '#/single', '#/double', '#/guide', '#/quiz/gross', '#/quiz/micro'
];
const PAGE_META = {
  home: { title: 'PathoNova · 星辰 · 病理读片室 — 2.2 网页演示', tab: null, light: false },
  gross: { title: '大体标本', tab: 'gross', light: false },
  micro: { title: '病理切片', tab: 'micro', light: false },
  single: { title: '单图浏览', tab: 'single', light: true },
  double: { title: '双图对照', tab: 'double', light: true },
  guide: { title: '使用指南', tab: 'guide', light: false }
};
const VALID_PAGES = new Set(['gross', 'micro', 'single', 'double', 'guide']);
const FALLBACK_FACTS = [{ year: '1543', label: '维萨里 · 《人体构造》' }];

function parseRoute(hash) {
  let raw = String(hash || '').trim();
  if (raw.startsWith('#')) raw = raw.slice(1);
  raw = raw.replace(/^\/+|\/+$/g, '');
  if (!raw || raw === 'home') return { name: 'home', page: 'home', raw: '#/' };
  if (VALID_PAGES.has(raw)) return { name: raw, page: raw, raw: `#/${raw}` };
  if (raw === 'quiz/gross' || raw === 'quiz/micro') {
    const kind = raw.split('/')[1];
    return { name: raw, page: kind, kind, quiz: true, raw: `#/${raw}` };
  }
  return null;
}

class App {
  constructor() {
    this.appEl = $('#app');
    this.homeScreen = $('#home-screen');
    this.topnav = $('#topnav');
    this.workspace = $('#workspace');
    this.pageFoot = $('#page-foot');
    this.veil = $('#transition-veil');
    this.toastRegion = $('#toast-region');
    this.stars = $$('.star-node');
    this.navTabButtons = $$('.nav-tab');
    this.soundButtons = $$('[data-sound-toggle]');
    this.motionButton = $('#motion-toggle');
    this.startButton = $('#start-btn');
    this.skipLink = $('.skip-link');
    this.chronYear = $('#chron-year');
    this.chronLabel = $('#chron-label');
    this.chronicleEl = $('.chronicle');
    this.homeStatus = $('#home-status');
    this.reducedMotion = Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

    this.manifest = [];
    this.facts = FALLBACK_FACTS.slice();
    this.albums = {};
    this.pages = {};
    this.single = null;
    this.double = null;

    this.currentPage = 'home';
    this.currentRoute = parseRoute('#/');
    this.warping = false;
    this._warpArrival = false;
    this._returnHomeAnim = false;
    this._toastTimer = 0;
    this._toastLeaveTimer = 0;
    this._chronTimer = 0;
    this._chronSwapTimer = 0;
    this._chronIndex = 0;
    this._starArtSet = false;

    this.sound = new SoundBank('./assets/sounds/');
    this.sky = new SkyRenderer($('#sky'), { reducedMotion: this.reducedMotion });
    this._updateSoundUI();
    this._updateMotionUI();
    this.skipLink?.addEventListener('click', (event) => {
      event.preventDefault();
      if (this.currentPage === 'home') {
        const preferred = this.stars.find((node) => node.dataset.star === '2') || this.startButton;
        preferred?.focus({ preventScroll: true });
      } else {
        this._focusPageHeading(this.currentRoute);
      }
    });
    this._bindGlobalEvents();
    this._bindHome();
    this._setupSingle();
    this._setupDouble();
  }

  async init() {
    const [manifestResult] = await Promise.all([this._loadManifest(), this._loadHistory()]);
    this._setupAlbums();
    if (this.manifest.length) {
      this.gross.loadDemos({ quiet: true });
      this.micro.loadDemos({ quiet: true });
    }
    this._seedDefaultViewers();
    this._populateCredits();
    this._updateHomeStatus();

    window.addEventListener('hashchange', () => {
      const route = parseRoute(location.hash);
      if (!route) {
        history.replaceState(null, '', '#/');
        this._renderRoute(parseRoute('#/'), { fromHash: true });
      } else {
        this._renderRoute(route, { fromHash: true });
      }
    });
    this._bindNav();
    this._syncStarArt();

    let route = parseRoute(location.hash);
    if (!route) {
      route = parseRoute('#/');
      if (location.hash) history.replaceState(null, '', '#/');
    }
    this._renderRoute(route, { initial: true });
    this.appEl.dataset.ready = 'true';
    if (!manifestResult.ok) {
      this.notify('示例图库暂不可用，你仍可选择本地图片体验全部功能。', { duration: 5200 });
    }
  }

  /* ───────────── data & credits ───────────── */

  async _loadManifest() {
    try {
      const response = await fetch('./demo/credits.json', { cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!Array.isArray(data)) throw new Error('invalid manifest');
      this.manifest = data.filter((entry) => entry && typeof entry.file === 'string' && (entry.kind === 'gross' || entry.kind === 'micro'));
      return { ok: true };
    } catch (error) {
      this.manifest = [];
      return { ok: false, error };
    }
  }

  async _loadHistory() {
    try {
      const response = await fetch('./assets/history.json', { cache: 'force-cache' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (Array.isArray(data) && data.length) this.facts = data;
    } catch { /* keep the built-in fallback */ }
    this._chronIndex = 0;
    this._renderChronicle();
  }

  _populateCredits() {
    const count = $('#credits-count');
    const host = $('#guide-credits');
    if (!host) return;
    if (!this.manifest.length) {
      if (count) count.textContent = '暂不可用';
      host.textContent = '示例图来源信息暂不可用；你仍然可以使用本地图片浏览和自测。';
      return;
    }
    if (count) count.textContent = `${this.manifest.length} 张 · 公开许可`;
    const intro = document.createElement('p');
    intro.textContent = '内置示例仅用于界面功能演示，全部来自公开许可素材；不代表真实病例，也不用于诊断。';
    const list = document.createElement('ul');
    for (const entry of this.manifest) {
      const li = document.createElement('li');
      const title = document.createElement('b');
      title.textContent = `${entry.titleZh || entry.file}${entry.kind === 'gross' ? '（大体）' : '（镜下）'}`;
      const meta = document.createElement('span');
      meta.textContent = `${entry.author || '作者见来源页'} · ${entry.license || '许可见来源页'} · `;
      li.append(title, meta);
      if (entry.sourcePage && /^https?:\/\//i.test(entry.sourcePage)) {
        const link = document.createElement('a');
        link.href = entry.sourcePage;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = '来源页 ↗';
        li.appendChild(link);
      }
      list.appendChild(li);
    }
    const full = document.createElement('a');
    full.className = 'credits-link';
    full.href = './demo/CREDITS.md';
    full.target = '_blank';
    full.rel = 'noopener noreferrer';
    full.textContent = '查看完整署名与许可 ↗';
    host.replaceChildren(intro, list, full);
  }

  _demoItems(kind) {
    return this.manifest.filter((entry) => entry.kind === kind).map(makeDemoItem);
  }

  /* ───────────── UI feedback ───────────── */

  notify(message, { duration = 3800 } = {}) {
    if (!this.toastRegion) return;
    clearTimeout(this._toastTimer);
    clearTimeout(this._toastLeaveTimer);
    this.toastRegion.replaceChildren();
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.textContent = message;
    this.toastRegion.appendChild(toast);
    this._toastTimer = setTimeout(() => {
      toast.classList.add('is-leaving');
      this._toastLeaveTimer = setTimeout(() => toast.remove(), 280);
    }, duration);
  }

  _flashVeil() {
    if (this.reducedMotion) return;
    this.veil.classList.remove('is-flashing');
    void this.veil.offsetWidth;
    this.veil.classList.add('is-flashing');
    setTimeout(() => this.veil.classList.remove('is-flashing'), 700);
  }

  _updateSoundUI() {
    const enabled = this.sound.enabled;
    this.appEl.dataset.sound = enabled ? 'on' : 'off';
    for (const button of this.soundButtons) {
      button.setAttribute('aria-pressed', String(enabled));
      button.setAttribute('aria-label', enabled ? '关闭音效' : '开启音效');
      button.title = `${enabled ? '关闭音效' : '开启音效'} · Ctrl+M`;
      const label = button.querySelector('.sound-label');
      if (label) label.textContent = enabled ? '音效开' : '音效关';
    }
  }

  _updateMotionUI() {
    const running = this.sky.motion;
    this.appEl.dataset.motion = running ? 'on' : 'off';
    if (!this.motionButton) return;
    this.motionButton.setAttribute('aria-pressed', String(running));
    this.motionButton.setAttribute('aria-label', running ? '暂停星空' : '启动星空');
    this.motionButton.title = running ? '暂停星空动画' : '启动星空动画';
    const label = this.motionButton.querySelector('.motion-label');
    if (label) label.textContent = running ? '暂停星空' : '启动星空';
  }

  _updateHomeStatus() {
    if (!this.homeStatus) return;
    const albums = Object.values(this.albums);
    const total = albums.reduce((sum, album) => sum + album.items.length, 0);
    const local = albums.reduce((sum, album) => sum + album.items.filter((item) => !item.builtIn).length, 0);
    if (!total) {
      this.homeStatus.textContent = '还没有图片 · 可添加本地图片或载入示例图';
    } else if (local > 0) {
      this.homeStatus.textContent = `已备好 ${total} 张 · 其中本地 ${local} 张 · 仅在本页打开`;
    } else {
      this.homeStatus.textContent = `示例图库已备好 · ${total} 张 · 仅在本页打开`;
    }
  }

  /* ───────────── chronicle ───────────── */

  _renderChronicle() {
    const fact = this.facts[this._chronIndex % this.facts.length] || FALLBACK_FACTS[0];
    if (this.chronYear) this.chronYear.textContent = fact.year;
    if (this.chronLabel) this.chronLabel.textContent = fact.label;
  }

  _restartChronicle() {
    clearInterval(this._chronTimer);
    this._chronTimer = 0;
    if (this.currentPage !== 'home' || !this.sky.motion || this.facts.length < 2) return;
    this._chronTimer = setInterval(() => this._advanceChronicle(), 6000);
  }

  _advanceChronicle() {
    if (!this.facts.length) return;
    clearTimeout(this._chronSwapTimer);
    if (!this.chronicleEl) {
      this._chronIndex = (this._chronIndex + 1) % this.facts.length;
      this._renderChronicle();
      return;
    }
    this.chronicleEl.classList.add('is-swapping');
    this._chronSwapTimer = setTimeout(() => {
      this._chronIndex = (this._chronIndex + 1) % this.facts.length;
      this._renderChronicle();
      this.chronicleEl.classList.remove('is-swapping');
    }, this.reducedMotion ? 0 : 280);
  }

  /* ───────────── home / star map ───────────── */

  _bindHome() {
    this.stars.forEach((node) => {
      const index = Number(node.dataset.star);
      node.addEventListener('pointerenter', () => this.sky.setHover(index));
      node.addEventListener('pointerleave', () => this.sky.setHover(-1));
      node.addEventListener('focus', () => this.sky.setHover(index));
      node.addEventListener('blur', () => this.sky.setHover(-1));
      node.addEventListener('click', () => this._onStarClick(index));
    });
    this.startButton?.addEventListener('click', () => this._onStarClick(2));
    this.motionButton?.addEventListener('click', () => {
      this.sky.setMotion(!this.sky.motion);
      this._updateMotionUI();
      if (!this.sky.motion) this.sound.play('tap');
      this._restartChronicle();
    });
    this.soundButtons.forEach((button) => {
      button.addEventListener('click', () => {
        this.sound.toggle();
        this._updateSoundUI();
      });
    });
    window.addEventListener('resize', () => this._syncStarArt(), { passive: true });
  }

  _syncStarArt() {
    if (this._starArtSet || window.innerWidth > 1040) return;
    for (const node of this.stars) {
      const index = Number(node.dataset.star);
      const art = node.querySelector('.star-art');
      if (art) art.style.setProperty('--sprite', `url("${this.sky.spriteDataUrl(index)}")`);
    }
    this._starArtSet = true;
  }

  _onStarClick(index) {
    if (this.currentPage !== 'home' || this.warping) return;
    const targetRoute = STAR_ROUTES[index];
    if (!targetRoute) return;
    if (this.sky.canAnimate) {
      this.warping = true;
      this.homeScreen.classList.add('is-warping');
      this.sound.play(`star${index}`);
      this.sky.startWarp(index, () => {
        if (!this.warping) return;
        this.warping = false;
        this._warpArrival = true;
        this.sound.play('open');
        this._setHash(targetRoute);
      });
    } else {
      this.sound.play('tab');
      this._warpArrival = false;
      this._setHash(targetRoute);
    }
  }

  /* ───────────── single viewer ───────────── */

  _setupSingle() {
    const page = $('#page-single');
    const viewerRoot = $('#single-viewer');
    const state = {
      page,
      item: null,
      titleEl: $('#single-title'),
      resetBtn: page.querySelector('[data-single-action="reset"]'),
      clearBtn: page.querySelector('[data-single-action="clear"]'),
      input: $('#single-file')
    };
    this.single = state;
    state.viewer = new ImageViewer(viewerRoot, {
      metaEl: page.querySelector('.viewer-foot [data-viewer-meta]'),
      onStateChange: (detail) => this._onSingleViewerState(detail),
      onEmptyActivate: () => state.input.click()
    });
    state.viewer.setItem(null);
    page.addEventListener('click', (event) => {
      const button = event.target.closest('[data-single-action]');
      if (!button || button.disabled || !page.contains(button)) return;
      const action = button.dataset.singleAction;
      if (action === 'pick') state.input.click();
      else if (action === 'reset') state.viewer.reset();
      else if (action === 'clear') this._clearSingle();
      else if (action === 'demo') this._loadSingleDemo();
    });
    state.input.addEventListener('change', () => {
      const files = fileListFromInput(state.input);
      if (files.length) this._singleFromFiles(files);
    });
    this._bindDropZone(page, {
      onFiles: (files) => this._singleFromFiles(files),
      setActive: (active) => page.classList.toggle('is-dragover', active)
    });
  }

  _onSingleViewerState(detail) {
    const state = this.single;
    if (!state) return;
    const item = detail.item;
    state.resetBtn.disabled = detail.state !== 'image';
    state.clearBtn.disabled = !item;
    if (item) {
      state.titleEl.textContent = item.name;
      state.titleEl.title = item.name;
    } else {
      state.titleEl.textContent = '选择本地图片开始浏览';
      state.titleEl.removeAttribute('title');
    }
  }

  _replaceSingle(item) {
    const state = this.single;
    if (!state) return;
    disposeItem(state.item);
    state.item = item || null;
    state.viewer.setItem(state.item);
  }

  _clearSingle() {
    if (!this.single?.item) return;
    this._replaceSingle(null);
    this.sound.play('tap');
  }

  _loadSingleDemo() {
    const demo = this._demoItems('micro')[0] || this._demoItems('gross')[0];
    if (!demo) {
      this.notify('示例图库暂不可用，请选择本地图片。');
      return;
    }
    this._replaceSingle(demo);
    this.sound.play('tap');
  }

  _singleFromFiles(files) {
    const supported = files.filter((file) => isSupportedName(file.name));
    if (!supported.length) {
      this.notify(`没有找到支持的图片（${ACCEPT_LABEL}）。`);
      return;
    }
    const file = supported[0];
    this._replaceSingle(makeLocalItem(file));
    if (supported.length > 1) this.notify(`单图浏览一次显示一张，已打开「${file.name}」。`, { duration: 3000 });
  }

  /* ───────────── double viewer ───────────── */

  _setupDouble() {
    const page = $('#page-double');
    const state = {
      page,
      viewers: [],
      items: [null, null],
      titles: [$('#double-file-0'), $('#double-file-1')],
      resets: [],
      clears: [],
      inputs: [],
      panes: $$('.pane', page)
    };
    this.double = state;
    for (let side = 0; side < 2; side += 1) {
      const pane = state.panes[side];
      const viewerRoot = $(`#double-viewer-${side}`);
      state.resets.push(pane.querySelector(`[data-double-action="reset"][data-side="${side}"]`));
      state.clears.push(pane.querySelector(`[data-double-action="clear"][data-side="${side}"]`));
      state.inputs.push($(`#double-file-input-${side}`));
      const viewer = new ImageViewer(viewerRoot, {
        metaEl: pane.querySelector('.viewer-foot [data-viewer-meta]'),
        onStateChange: (detail) => this._onDoubleViewerState(side, detail),
        onEmptyActivate: () => state.inputs[side].click()
      });
      state.viewers.push(viewer);
      viewer.setItem(null);
      state.inputs[side].addEventListener('change', () => {
        const files = fileListFromInput(state.inputs[side]);
        if (files.length) this._doubleFromPicker(side, files);
      });
      this._bindDropZone(pane, {
        onFiles: (files) => this._doubleFromDrop(side, files),
        setActive: (active) => pane.classList.toggle('is-dragover', active)
      });
    }
    page.addEventListener('click', (event) => {
      const button = event.target.closest('[data-double-action]');
      if (!button || button.disabled || !page.contains(button)) return;
      const side = Number(button.dataset.side);
      const action = button.dataset.doubleAction;
      if (action === 'pick') state.inputs[side].click();
      else if (action === 'reset') state.viewers[side].reset();
      else if (action === 'clear') this._clearDouble(side);
      else if (action === 'demo') this._loadDoubleDemo(side);
    });
  }

  _onDoubleViewerState(side, detail) {
    const state = this.double;
    if (!state) return;
    const item = state.items[side];
    state.resets[side].disabled = detail.state !== 'image';
    state.clears[side].disabled = !item;
    if (item) {
      state.titles[side].textContent = item.name;
      state.titles[side].title = item.name;
    } else {
      state.titles[side].textContent = '可同时选择两张图片';
      state.titles[side].removeAttribute('title');
    }
  }

  _setDoubleItem(side, item) {
    const state = this.double;
    if (!state) return;
    disposeItem(state.items[side]);
    state.items[side] = item || null;
    state.viewers[side].setItem(state.items[side]);
  }

  _clearDouble(side) {
    if (!this.double?.items[side]) return;
    this._setDoubleItem(side, null);
    this.sound.play('tap');
  }

  _loadDoubleDemo(side) {
    const primary = side === 0 ? 'gross' : 'micro';
    const secondary = side === 0 ? 'micro' : 'gross';
    const demo = this._demoItems(primary)[0] || this._demoItems(secondary)[0];
    if (!demo) {
      this.notify('示例图库暂不可用，请选择本地图片。');
      return;
    }
    this._setDoubleItem(side, demo);
    this.sound.play('tap');
  }

  _doubleFromPicker(side, files) {
    const supported = files.filter((file) => isSupportedName(file.name));
    if (!supported.length) {
      this.notify(`没有找到支持的图片（${ACCEPT_LABEL}）。`);
      return;
    }
    if (supported.length >= 2) {
      // Matches the desktop behaviour: selecting two files fills left then right.
      this._setDoubleItem(0, makeLocalItem(supported[0]));
      this._setDoubleItem(1, makeLocalItem(supported[1]));
      if (supported.length > 2) this.notify('双图对照一次展示两张，已打开所选的前两张。', { duration: 3000 });
    } else {
      this._setDoubleItem(side, makeLocalItem(supported[0]));
    }
  }

  _doubleFromDrop(side, files) {
    const supported = files.filter((file) => isSupportedName(file.name));
    if (!supported.length) {
      this.notify(`没有找到支持的图片（${ACCEPT_LABEL}）。`);
      return;
    }
    if (supported.length >= 2) {
      // Matches the desktop behaviour: two or more dropped files fill left, then right.
      this._setDoubleItem(0, makeLocalItem(supported[0]));
      this._setDoubleItem(1, makeLocalItem(supported[1]));
      if (supported.length > 2) this.notify('每侧只保留一张图片；已取拖入内容中的前两张。', { duration: 3000 });
    } else {
      this._setDoubleItem(side, makeLocalItem(supported[0]));
    }
  }

  _seedDefaultViewers() {
    const micro = this._demoItems('micro');
    const gross = this._demoItems('gross');
    if (micro[0] || gross[0]) this._replaceSingle(micro[0] || gross[0]);
    const left = gross[0] || micro[0] || null;
    const right = micro[0] || gross[1] || null;
    if (left) this._setDoubleItem(0, left);
    if (right) this._setDoubleItem(1, right);
  }

  /* ───────────── drag & drop helper ───────────── */

  _hasFiles(event) {
    const types = event.dataTransfer && event.dataTransfer.types;
    return Boolean(types && Array.from(types).includes('Files'));
  }

  _bindDropZone(element, { onFiles, setActive }) {
    let depth = 0;
    element.addEventListener('dragenter', (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      depth += 1;
      setActive(true);
    });
    element.addEventListener('dragover', (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      event.stopPropagation();
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
      setActive(true);
    });
    element.addEventListener('dragleave', (event) => {
      if (!this._hasFiles(event)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setActive(false);
    });
    element.addEventListener('drop', async (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      event.stopPropagation();
      depth = 0;
      setActive(false);
      try {
        const files = await collectDroppedFiles(event.dataTransfer);
        if (!files.length) {
          this.notify('没有找到可读取的图片文件。');
          return;
        }
        onFiles(files);
      } catch {
        this.notify('读取拖入的内容失败，请改用按钮选择。');
      }
    });
  }

  /* ───────────── navigation & routing ───────────── */

  _bindGlobalEvents() {
    document.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'm') {
        event.preventDefault();
        this.sound.toggle();
        this._updateSoundUI();
        return;
      }
      if (event.altKey && event.key === 'Home') {
        event.preventDefault();
        this._goHome();
        return;
      }
      if (event.key === 'Escape' && !event.defaultPrevented) {
        if (this.currentPage !== 'home') {
          event.preventDefault();
          this._goHome();
        }
        return;
      }
      if (this.currentPage === 'home' || event.defaultPrevented) return;
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      const target = event.target;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return;
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      const album = this.albums[this.currentPage];
      if (!album) return;
      event.preventDefault();
      album.move(event.key === 'ArrowLeft' ? -1 : 1);
    });
    // Dropping a file outside a drop zone must never navigate the tab away.
    window.addEventListener('dragover', (event) => {
      if (this._hasFiles(event)) event.preventDefault();
    });
    window.addEventListener('drop', (event) => {
      if (!this._hasFiles(event)) return;
      event.preventDefault();
      if (!this.currentPage || this.currentPage === 'home') {
        this.notify('先打开单图浏览、双图对照或相册，再把图片拖进来。', { duration: 3200 });
      } else if (this.currentPage === 'guide') {
        this.notify('请到「单图浏览」「双图对照」或相册页面拖入图片。', { duration: 3200 });
      } else if (this.currentPage === 'double') {
        this.notify('请把图片拖进左栏或右栏，或点击该栏的「选择图片」。', { duration: 3200 });
      }
    });
  }

  _bindNav() {
    for (const tabButton of this.navTabButtons) {
      tabButton.addEventListener('click', () => {
        const tab = tabButton.dataset.tab;
        if (!tab) return;
        if (this.currentPage === tab) {
          const album = this.albums[tab];
          if (album && album.testing) {
            album.resetFilter();
            history.replaceState(null, '', `#/${tab}`);
            this.currentRoute = parseRoute(`#/${tab}`);
          }
          this._focusPageHeading(this.currentRoute);
          return;
        }
        this.sound.play('tab');
        this._warpArrival = false;
        this._returnHomeAnim = false;
        this._setHash(`#/${tab}`);
      });
    }
    for (const homeLink of $$('[data-home-link]')) {
      homeLink.addEventListener('click', (event) => {
        event.preventDefault();
        this._goHome();
      });
    }
  }

  _goHome() {
    if (this.currentPage === 'home' || this.warping) return;
    this.sound.play(this.sky.motion ? 'home' : 'tab');
    this._returnHomeAnim = true;
    this._warpArrival = false;
    this._setHash('#/');
  }

  _setHash(target) {
    if (location.hash === target) this._renderRouteIfPossible(target);
    else location.hash = target;
  }

  _renderRouteIfPossible(target) {
    const route = parseRoute(target);
    if (route) this._renderRoute(route, { fromHash: true });
  }

  _syncNav(route) {
    const activeTab = PAGE_META[route.page]?.tab || null;
    for (const button of this.navTabButtons) {
      const active = button.dataset.tab === activeTab;
      button.classList.toggle('is-active', active);
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    }
  }

  _focusPageHeading(route = this.currentRoute) {
    let target = null;
    if (route.quiz && route.kind) target = this.albums[route.kind]?.refs.title;
    else if (route.page === 'gross' || route.page === 'micro') target = this.albums[route.page]?.refs.heading;
    else if (route.page === 'single') target = $('#single-heading');
    else if (route.page === 'double') target = $('#double-heading');
    else if (route.page === 'guide') target = $('#guide-heading');
    if (target) {
      try { target.focus({ preventScroll: true }); } catch { target.focus(); }
    }
  }

  _renderRoute(route, { initial = false } = {}) {
    const previousPage = this.currentPage;
    const previousName = this.currentRoute ? this.currentRoute.name : null;
    this.currentRoute = route;
    this.currentPage = route.page;
    const isHome = route.page === 'home';
    this.appEl.dataset.page = route.page;
    this.homeScreen.classList.remove('is-warping');
    this.homeScreen.hidden = !isHome;
    this.topnav.hidden = isHome;
    this.workspace.hidden = isHome;
    this.pageFoot.hidden = isHome;

    for (const [name, element] of Object.entries(this.pages)) {
      if (name === 'home') continue;
      const active = !isHome && name === route.page;
      element.hidden = !active;
      element.classList.toggle('is-active', active);
      if (!active) element.classList.remove('page-reveal');
    }

    if (isHome) {
      this.workspace.classList.remove('light');
      this.pageFoot.classList.remove('light');
      this.sky.setMode('home');
      this._restartChronicle();
      if (previousPage !== 'home' && !initial) {
        if (this._returnHomeAnim) {
          this.homeScreen.classList.remove('home-return');
          void this.homeScreen.offsetWidth;
          this.homeScreen.classList.add('home-return');
          clearTimeout(this._homeReturnTimer);
          this._homeReturnTimer = setTimeout(() => this.homeScreen.classList.remove('home-return'), 620);
        }
      }
      this._returnHomeAnim = false;
      this._warpArrival = false;
      document.title = PAGE_META.home.title;
      this._updateHomeStatus();
      this._syncStarArt();
      if (!initial && previousPage !== 'home') {
        requestAnimationFrame(() => {
          const preferred = this.stars.find((node) => node.dataset.star === '2') || this.startButton;
          preferred?.focus({ preventScroll: true });
        });
      }
      return;
    }

    this._returnHomeAnim = false;
    this._stopChronicle();
    const meta = PAGE_META[route.page];
    this.workspace.classList.toggle('light', Boolean(meta.light));
    this.pageFoot.classList.toggle('light', Boolean(meta.light));
    this.sky.setMode('page');
    this._syncNav(route);
    const pageEl = this.pages[route.page];

    if (route.quiz && this.albums[route.kind]) {
      this.albums[route.kind].enterQuiz();
    }
    if (this.albums[route.page]) this.albums[route.page].show();

    const quizTitle = route.kind === 'gross' ? '大体自测' : '切片自测';
    document.title = `${route.quiz ? quizTitle : meta.title} · PathoNova 2.2 网页演示`;
    window.scrollTo(0, 0);

    const arrivedByWarp = this._warpArrival;
    this._warpArrival = false;
    const shouldReveal = arrivedByWarp || (!initial && previousPage !== 'home' && previousName !== route.name);
    if (shouldReveal) {
      for (const [name, element] of Object.entries(this.pages)) {
        if (name !== 'home') element.classList.remove('page-reveal');
      }
      void pageEl.offsetWidth;
      pageEl.classList.add('page-reveal');
      clearTimeout(this._revealTimer);
      this._revealTimer = setTimeout(() => pageEl.classList.remove('page-reveal'), 580);
    }
    if (arrivedByWarp) this._flashVeil();
    if (initial || previousName !== route.name) {
      requestAnimationFrame(() => this._focusPageHeading(route));
    }
  }

  _stopChronicle() {
    clearInterval(this._chronTimer);
    this._chronTimer = 0;
  }

  _setupAlbums() {
    const template = $('#tpl-album');
    const pagesRoot = $('#pages');
    const options = {
      manifest: this.manifest,
      template,
      pagesRoot,
      sound: this.sound,
      onNotify: (message, options) => this.notify(message, options),
      onUpdate: () => this._updateHomeStatus()
    };
    this.gross = new Album({ ...options, kind: 'gross', route: 'gross', pageId: 'page-gross' });
    this.micro = new Album({ ...options, kind: 'micro', route: 'micro', pageId: 'page-micro' });
    this.albums = { gross: this.gross, micro: this.micro };
    this.pages = {
      home: this.homeScreen,
      gross: this.gross.page,
      micro: this.micro.page,
      single: $('#page-single'),
      double: $('#page-double'),
      guide: $('#page-guide')
    };
  }
}

const app = new App();
app.init().catch((error) => {
  // Keep the UI honest if a browser API fails during boot.
  console.error('PathoNova demo failed to start:', error);
  const appEl = document.getElementById('app');
  if (appEl) appEl.dataset.ready = 'error';
  const status = document.getElementById('home-status');
  if (status) status.textContent = '页面初始化遇到问题，请刷新重试';
});
