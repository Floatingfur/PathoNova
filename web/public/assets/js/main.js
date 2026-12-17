import { SoundBank } from './sound.js';
import { SkyRenderer } from './sky.js';
import { AtlasIndex } from './atlas.js';
import { RecognizerPage } from './recognize.js';
import { BatchPage } from './batch.js';
import { ReportPage } from './report.js';
import {
  disposeItem, loadImageElement, makeLocalItem, resolveDisplayUrl
} from './files.js';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const STAR_ROUTES = [
  '#/gross', '#/micro', '#/recognize', '#/batch', '#/report', '#/quiz/gross', '#/quiz/micro'
];
const PAGE_META = {
  home: { title: 'PathoNova · 星辰 · 病理读片室 — 2.2 本地版', tab: null, light: false, hash: '#/' },
  gross: { title: '大体标本', tab: 'gross', light: false, hash: '#/gross' },
  micro: { title: '病理切片', tab: 'micro', light: false, hash: '#/micro' },
  recognize: { title: '图像识别', tab: 'recognize', light: true, hash: '#/recognize' },
  batch: { title: '批量识别', tab: 'batch', light: true, hash: '#/batch' },
  report: { title: '数据与评测', tab: 'report', light: false, hash: '#/report' }
};
const HISTORY_KEY = 'pathonova-study:history';
const FALLBACK_FACTS = [{ year: '1543', label: '维萨里 · 《人体构造》' }];

function parseRoute(hash) {
  let raw = String(hash || '').trim();
  if (raw.startsWith('#')) raw = raw.slice(1);
  raw = raw.replace(/^\/+|\/+$/g, '');
  if (!raw || raw === 'home') return { name: 'home', page: 'home', raw: '#/' };
  if (['gross', 'micro', 'recognize', 'batch', 'report'].includes(raw)) {
    return { name: raw, page: raw, raw: `#/${raw}` };
  }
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
    this.resumeButton = $('#resume-btn');
    this.resumeLabel = $('#resume-label');
    this.resumeTarget = $('#resume-target');
    this.chronYear = $('#chron-year');
    this.chronLabel = $('#chron-label');
    this.chronicleEl = $('.chronicle');
    this.homeVisited = $('#home-visited');
    this.skipLink = $('.skip-link');
    this.reducedMotion = Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

    this.rows = [];
    this.book = {};
    this.rowByI = new Map();
    this.history = [];
    this.atlasPixels = [];
    this.atlasIndex = null;
    this.recognizer = null;
    this.batch = null;
    this.report = null;
    this.pages = {};
    this.facts = FALLBACK_FACTS.slice();
    this._chronIndex = 0;

    this.engine = null;
    this.enginePromise = null;
    this._engineListeners = new Set();

    this.currentPage = 'home';
    this.currentRoute = parseRoute('#/');
    this.warping = false;
    this._warpArrival = false;
    this._returnHomeAnim = false;
    this._pendingResumeRow = null;
    this._pendingInspect = null;
    this._starArtSet = false;
    this._toastTimer = 0;
    this._toastLeaveTimer = 0;
    this._chronTimer = 0;
    this._chronSwapTimer = 0;

    this.sound = new SoundBank('./assets/sounds/');
    this.sky = new SkyRenderer($('#sky'), { reducedMotion: this.reducedMotion });
    this._updateSoundUI();
    this._updateMotionUI();
    this._bindGlobalEvents();
    this._bindHome();
  }

  async init() {
    const [rows, book] = await Promise.all([this._loadJson('./demo/atlas.json', []), this._loadJson('./demo/book.json', {})]);
    await this._loadHistory();
    this.rows = Array.isArray(rows) ? rows : [];
    this.book = book && typeof book === 'object' ? book : {};
    for (const row of this.rows) this.rowByI.set(row.i, row);
    this.rows.sort((a, b) => a.i - b.i);
    this._historyLoad();

    this.atlasIndex = new AtlasIndex(this, { rows: this.rows, book: this.book });
    this.atlasIndex.createPages($('#tpl-atlas'), $('#pages'));
    this.pages = {
      home: this.homeScreen,
      gross: this.atlasIndex.pages.gross.page,
      micro: this.atlasIndex.pages.micro.page,
      recognize: $('#page-recognize'),
      batch: $('#page-batch'),
      report: $('#page-report')
    };
    this.recognizer = new RecognizerPage(this, { book: this.book, atlasIndex: this.atlasIndex });
    this.batch = new BatchPage(this, { book: this.book, atlasIndex: this.atlasIndex });
    this.report = new ReportPage(this, { book: this.book, atlasRows: this.rows });

    this._bindNav();
    window.addEventListener('hashchange', () => {
      const route = parseRoute(location.hash);
      if (!route) {
        history.replaceState(null, '', '#/');
        this._renderRoute(parseRoute('#/'), { fromHash: true });
      } else {
        this._renderRoute(route, { fromHash: true });
      }
    });
    this._syncStarArt();
    this._updateHomeUI();

    let route = parseRoute(location.hash);
    if (!route) {
      route = parseRoute('#/');
      if (location.hash) history.replaceState(null, '', '#/');
    }
    this._renderRoute(route, { initial: true });
    this.appEl.dataset.ready = 'true';
    // Preload the tiny 32x32 demo-atlas fingerprints once; recognition awaits this before matching.
    this._atlasPixelsPromise = this._loadAtlasPixels();
    window.addEventListener('resize', () => this._syncStarArt(), { passive: true });
  }

  async _loadJson(url, fallback) {
    try {
      const response = await fetch(url, { cache: 'force-cache' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } catch {
      return fallback;
    }
  }

  async _loadHistory() {
    try {
      const data = await this._loadJson('./assets/history.json', null);
      if (Array.isArray(data) && data.length) this.facts = data;
    } catch { /* keep fallback */ }
    this._chronIndex = 0;
    this._renderChronicle();
  }

  /* ───────────── local history & local image matching ───────────── */

  _historyLoad() {
    try {
      const raw = window.localStorage.getItem(HISTORY_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      const seen = new Set();
      this.history = [];
      if (Array.isArray(parsed)) {
        for (const value of parsed) {
          if (!Number.isInteger(value) || !this.rowByI.has(value) || seen.has(value)) continue;
          seen.add(value);
          this.history.push(value);
        }
      }
    } catch { this.history = []; }
  }

  _historySave() {
    try { window.localStorage.setItem(HISTORY_KEY, JSON.stringify(this.history)); } catch { /* session only */ }
  }

  recordVisit(row) {
    if (!row || !Number.isInteger(row.i)) return;
    const before = this.history.length;
    this.history = this.history.filter((value) => value !== row.i);
    this.history.push(row.i);
    if (this.history.length > 2000) this.history = this.history.slice(-2000);
    this._historySave();
    this._updateHomeUI();
  }

  _lastHistoryRow() {
    if (!this.history.length) return null;
    return this.rowByI.get(this.history[this.history.length - 1]) || null;
  }

  _updateHomeUI() {
    const grossRows = this.rows.filter((r) => r.kind === 'gross');
    const microRows = this.rows.filter((r) => r.kind === 'micro');
    const grossIds = new Set(grossRows.map((r) => r.id));
    const microIds = new Set(microRows.map((r) => r.id));
    const hintGross = $('[data-home-hint="gross"]');
    const hintMicro = $('[data-home-hint="micro"]');
    if (hintGross) hintGross.textContent = `${grossIds.size} 个病变   ·   ${grossRows.length} 张图`;
    if (hintMicro) hintMicro.textContent = `${microIds.size} 个病变   ·   ${microRows.length} 张图`;
    if (this.stars[0]) this.stars[0].setAttribute('aria-label', `进入大体标本：${grossIds.size} 个病变，${grossRows.length} 张图`);
    if (this.stars[1]) this.stars[1].setAttribute('aria-label', `进入病理切片：${microIds.size} 个病变，${microRows.length} 张图`);
    if (this.homeVisited) this.homeVisited.textContent = `已浏览 ${new Set(this.history).size} / ${this.rows.length} 张`;
    const last = this._lastHistoryRow();
    if (last) {
      this.resumeLabel.textContent = '继续复习';
      this.resumeTarget.textContent = `${last.kind === 'gross' ? '大体' : '切片'} / ${this.book[last.id]?.name || ''}`;
      this.resumeButton.title = `继续复习：${last.kind === 'gross' ? '大体标本' : '病理切片'} / ${this.book[last.id]?.name || ''}`;
    } else {
      this.resumeLabel.textContent = '开始复习';
      this.resumeTarget.textContent = '大体标本';
      this.resumeButton.title = '开始复习 · 大体标本';
    }
  }

  async _loadAtlasPixels() {
    const loadOne = async (row) => {
      try {
        // A stalled example image must not keep the whole local-match index
        // (or the recognition result that waits briefly for it) pending forever.
        const img = await Promise.race([
          loadImageElement(row.url),
          new Promise((_, reject) => setTimeout(() => reject(new Error('示例图预载超时')), 15000))
        ]);
        const canvas = document.createElement('canvas');
        canvas.width = 32; canvas.height = 32;
        const ctx = canvas.getContext('2d', { willReadFrequently: true });
        ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(img, 0, 0, 32, 32);
        const data = ctx.getImageData(0, 0, 32, 32).data;
        const vector = new Uint8Array(32 * 32 * 3);
        for (let i = 0, j = 0; i < data.length; i += 4) {
          vector[j++] = data[i]; vector[j++] = data[i + 1]; vector[j++] = data[i + 2];
        }
        return { i: row.i, id: row.id, kind: row.kind, pixels: vector, note: row.note || '' };
      } catch { return null; }
    };
    const values = await Promise.all(this.rows.map(loadOne));
    this.atlasPixels = values.filter(Boolean);
  }

  async ensureAtlasPixels(timeoutMs = 0) {
    if (!this._atlasPixelsPromise) this._atlasPixelsPromise = this._loadAtlasPixels();
    if (!timeoutMs) return this._atlasPixelsPromise;
    let timer = null;
    try {
      await Promise.race([
        this._atlasPixelsPromise,
        new Promise((resolve) => { timer = setTimeout(resolve, timeoutMs); })
      ]);
    } finally {
      if (timer) clearTimeout(timer);
    }
    return this.atlasPixels;
  }

  findLocalMatch(vector) {
    if (!vector || !this.atlasPixels.length) return null;
    const distance = (a, b) => {
      let sum = 0;
      for (let i = 0; i < a.length; i += 1) sum += Math.abs(a[i] - b[i]);
      return sum / a.length;
    };
    let best = -1; let bestDist = Infinity;
    for (let j = 0; j < this.atlasPixels.length; j += 1) {
      const d = distance(this.atlasPixels[j].pixels, vector);
      if (d < bestDist) { bestDist = d; best = j; }
    }
    const ref = this.atlasPixels[best];
    if (!ref || bestDist > 3.8) return null;
    for (let j = 0; j < this.atlasPixels.length; j += 1) {
      const other = this.atlasPixels[j];
      if (j === best || other.id === ref.id) continue;
      if (distance(other.pixels, vector) < 4.0) return null;
    }
    const row = this.rowByI.get(ref.i);
    if (!row) return null;
    return { index: row.i, id: row.id, kind: row.kind, name: this.book[row.id]?.name || row.id, note: row.note || '' };
  }

  async _vectorFromImage(img) {
    const canvas = document.createElement('canvas');
    canvas.width = 32; canvas.height = 32;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img, 0, 0, 32, 32);
    const data = ctx.getImageData(0, 0, 32, 32).data;
    const vector = new Uint8Array(32 * 32 * 3);
    for (let i = 0, j = 0; i < data.length; i += 4) {
      vector[j++] = data[i]; vector[j++] = data[i + 1]; vector[j++] = data[i + 2];
    }
    return vector;
  }

  async matchFile(file) {
    let item = null;
    try {
      await this.ensureAtlasPixels();
      item = makeLocalItem(file);
      const url = await resolveDisplayUrl(item);
      const img = await loadImageElement(url);
      const vector = await this._vectorFromImage(img);
      return this.findLocalMatch(vector);
    } catch {
      return null;
    } finally {
      disposeItem(item);
    }
  }

  /* ───────────── recognition engine (lazy; runs locally) ───────────── */

  async getEngine(onProgress) {
    if (typeof onProgress === 'function') this._engineListeners.add(onProgress);
    try {
      if (this.engine) return this.engine;
      if (!this.enginePromise) {
        this.enginePromise = (async () => {
          const mod = await import('./engine.js');
          const Engine = mod.SliceEngine || mod.StudyEngine || mod.default;
          if (typeof Engine !== 'function') throw new Error('识别引擎模块未正确导出');
          const instance = new Engine();
          const report = (value) => {
            for (const listener of this._engineListeners) {
              try { listener(value); } catch { /* listener errors are ignored */ }
            }
          };
          if (typeof instance.load === 'function') await instance.load(report);
          else if (typeof instance.init === 'function') await instance.init(report);
          this.engine = instance;
          return instance;
        })().catch((error) => {
          this.enginePromise = null;
          const friendly = new Error(`本机识别模型加载失败：${error?.message || error}。请检查网络连接后重试。`);
          throw friendly;
        });
      }
      return await this.enginePromise;
    } finally {
      if (typeof onProgress === 'function') this._engineListeners.delete(onProgress);
    }
  }

  /* ───────────── feedback & chrome ───────────── */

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

  _stopChronicle() {
    clearInterval(this._chronTimer);
    this._chronTimer = 0;
  }

  /* ───────────── home / star map ───────────── */

  _bindHome() {
    this.stars.forEach((node) => {
      const index = Number(node.dataset.star);
      node.addEventListener('pointerenter', () => this.sky.setHover(index));
      node.addEventListener('pointerleave', () => this.sky.setHover(-1));
      node.addEventListener('focus', () => this.sky.setHover(index));
      node.addEventListener('blur', () => this.sky.setHover(-1));
      node.addEventListener('click', () => {
        this._pendingResumeRow = null;
        this._onStarClick(index);
      });
    });
    this.resumeButton?.addEventListener('click', () => {
      const last = this._lastHistoryRow();
      if (last) {
        this._pendingResumeRow = last;
        this._onStarClick(last.kind === 'micro' ? 1 : 0);
      } else {
        this._pendingResumeRow = null;
        this._onStarClick(0);
      }
    });
    this.motionButton?.addEventListener('click', () => {
      this.sky.setMotion(!this.sky.motion);
      this._updateMotionUI();
      if (!this.sky.motion) this.sound.play('tap');
      this._restartChronicle();
    });
    for (const button of this.soundButtons) {
      button.addEventListener('click', () => {
        this.sound.toggle();
        this._updateSoundUI();
      });
    }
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

  /* ───────────── navigation ───────────── */

  _bindNav() {
    for (const tabButton of this.navTabButtons) {
      tabButton.addEventListener('click', () => {
        const tab = tabButton.dataset.tab;
        if (!tab || !PAGE_META[tab]) return;
        if (this.currentPage === tab && !(this.currentRoute?.quiz)) {
          this._focusPageHeading(this.currentRoute);
          return;
        }
        this.sound.play('tab');
        this._warpArrival = false;
        this._returnHomeAnim = false;
        this._pendingResumeRow = null;
        this._pendingInspect = null;
        this._setHash(PAGE_META[tab].hash);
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
    this._pendingResumeRow = null;
    this._pendingInspect = null;
    this._setHash('#/');
  }

  openPage(page, { from = 'nav' } = {}) {
    if (!PAGE_META[page]) return;
    if (this.currentPage === page) {
      this._renderRoute(parseRoute(PAGE_META[page].hash), { fromHash: true });
      return;
    }
    this._warpArrival = false;
    this._returnHomeAnim = false;
    if (from === 'nav') this.sound.play('tab');
    this._setHash(PAGE_META[page].hash);
  }

  _setHash(target) {
    if (location.hash === target) this._renderRoute(parseRoute(target), { fromHash: true });
    else location.hash = target;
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
    if (route.page === 'gross' || route.page === 'micro') target = this.atlasIndex.pages[route.page]?.refs.title;
    else if (route.page === 'recognize') target = $('#recognize-heading');
    else if (route.page === 'batch') target = $('#batch-heading');
    else if (route.page === 'report') target = $('#report-heading');
    if (target) {
      try { target.focus({ preventScroll: true }); } catch { target.focus(); }
    }
  }

  _renderRoute(route, { initial = false } = {}) {
    const previousPage = this.currentPage;
    const previousName = this.currentRoute ? this.currentRoute.name : null;
    if (previousPage !== route.page && previousPage !== 'home') {
      this.pages[previousPage]?.onLeave?.();
    }
    this.currentRoute = route;
    this.currentPage = route.page;
    this.appEl.dataset.page = route.page;
    const isHome = route.page === 'home';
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
      if (previousPage !== 'home' && !initial && this._returnHomeAnim) {
        this.homeScreen.classList.remove('home-return');
        void this.homeScreen.offsetWidth;
        this.homeScreen.classList.add('home-return');
        clearTimeout(this._homeReturnTimer);
        this._homeReturnTimer = setTimeout(() => this.homeScreen.classList.remove('home-return'), 620);
      }
      this._returnHomeAnim = false;
      this._warpArrival = false;
      document.title = PAGE_META.home.title;
      this._updateHomeUI();
      this._syncStarArt();
      if (!initial && previousPage !== 'home') {
        requestAnimationFrame(() => this.resumeButton?.focus({ preventScroll: true }));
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
    window.scrollTo(0, 0);

    const album = this.atlasIndex.pages[route.page];
    if (album) {
      if (route.quiz) {
        this._pendingResumeRow = null;
        album.enterQuiz();
      } else {
        const pending = this._pendingResumeRow;
        this._pendingResumeRow = null;
        if (pending && pending.kind === route.page) album.jumpToRow(pending);
        album.onShow();
      }
    } else if (route.page === 'recognize') {
      this.recognizer.onShow();
      const pending = this._pendingInspect;
      this._pendingInspect = null;
      if (pending) this.recognizer.inspect(pending.file, pending.mode, pending.site);
    } else if (route.page === 'batch') {
      this.batch.onShow();
    } else if (route.page === 'report') {
      this.report.onShow();
    }

    const quizTitle = route.kind === 'gross' ? '大体自测' : '切片自测';
    document.title = `${route.quiz ? quizTitle : meta.title} · PathoNova 2.2 本地版`;
    const arrivedByWarp = this._warpArrival;
    this._warpArrival = false;
    const shouldReveal = arrivedByWarp || (!initial && previousPage !== 'home' && previousName !== route.name);
    if (shouldReveal) {
      for (const [name, element] of Object.entries(this.pages)) {
        if (name !== 'home') element.classList.remove('page-reveal');
      }
      const pageEl = this.pages[route.page];
      void pageEl.offsetWidth;
      pageEl.classList.add('page-reveal');
      clearTimeout(this._revealTimer);
      this._revealTimer = setTimeout(() => pageEl.classList.remove('page-reveal'), 580);
    }
    if (arrivedByWarp) this._flashVeil();
    if (initial || previousName !== route.name) requestAnimationFrame(() => this._focusPageHeading(route));
  }

  inspectBatchItem(item, mode, site) {
    if (!item || !item.file) return;
    this._pendingInspect = { file: item.file, mode: mode || 'auto', site: site || '' };
    this.openPage('recognize', { from: 'batch' });
  }

  /* ───────────── global events ───────────── */

  _bindGlobalEvents() {
    this.skipLink?.addEventListener('click', (event) => {
      event.preventDefault();
      if (this.currentPage === 'home') {
        const preferred = this.stars.find((node) => node.dataset.star === '2') || this.resumeButton;
        preferred?.focus({ preventScroll: true });
      } else {
        this._focusPageHeading(this.currentRoute);
      }
    });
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
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
      const target = event.target;
      if (target && (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable)) return;
      if (this.currentPage !== 'gross' && this.currentPage !== 'micro') return;
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      const album = this.atlasIndex.pages[this.currentPage];
      if (!album) return;
      event.preventDefault();
      album.move(event.key === 'ArrowLeft' ? -1 : 1);
    });
    window.addEventListener('dragover', (event) => {
      if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files')) event.preventDefault();
    });
    window.addEventListener('drop', (event) => {
      if (!event.dataTransfer || !Array.from(event.dataTransfer.types || []).includes('Files')) return;
      event.preventDefault();
      if (this.currentPage === 'home' || this.currentPage === 'report' || this.currentPage === 'gross' || this.currentPage === 'micro') {
        this.notify('请到「图像识别」或「批量识别」页面添加图片，或直接点击星系浏览图谱。', { duration: 3400 });
      }
    });
  }
}

const app = new App();
app.init().catch((error) => {
  console.error('PathoNova demo failed to start:', error);
  const appEl = document.getElementById('app');
  if (appEl) appEl.dataset.ready = 'error';
  const status = document.getElementById('home-visited');
  if (status) status.textContent = '页面初始化遇到问题，请刷新重试';
});

// Expose a tiny read-only inspection hook for local tests and debugging.
window.__pathonova = {
  get page() { return app.currentPage; },
  get rows() { return app.rows; },
  get book() { return app.book; },
  get history() { return app.history.slice(); },
  get engineReady() { return Boolean(app.engine); }
};
