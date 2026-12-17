import { ImageViewer } from './viewer.js';
import { renderEvidence, chapterSortKey } from './evidence.js';

const KIND_LABEL = { gross: '大体标本', micro: '病理切片' };
const DIR_LABEL = { gross: '大体目录', micro: '切片目录' };
const SEARCH_HINT = {
  gross: '搜索病名、别名或大体特征',
  micro: '搜索病名、别名或镜下特征'
};
const PAIR_ICON = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4.5" width="16" height="15" rx="2.6"/><path d="M4 14.8h16M8 8.5h8M8 11.5h5"/><path d="M15.5 17.2h2.8"/></svg>';

function setPairLabel(button, text) {
  button.innerHTML = PAIR_ICON;
  const span = document.createElement('span');
  span.textContent = text;
  button.appendChild(span);
}

function cleanText(value = '') {
  return String(value).toLowerCase().replace(/\s+/g, '').replace(/粘/g, '黏').replace(/食道/g, '食管');
}

export class AtlasIndex {
  constructor(app, { rows, book }) {
    this.app = app;
    this.rows = rows;
    this.book = book;
    this.by = new Map();
    for (const row of rows) {
      if (!this.by.has(row.id)) this.by.set(row.id, []);
      this.by.get(row.id).push(row);
    }
    this.pages = {};
  }

  createPages(template, pagesRoot) {
    for (const kind of ['gross', 'micro']) {
      const page = new AtlasPage(this, kind, template, pagesRoot);
      this.pages[kind] = page;
    }
  }

  jump(kind, id, rowI = null) {
    const page = this.pages[kind];
    if (!page || !page.by.has(id)) return false;
    page.preview = null;
    page.setSelection(id, rowI, { search: '', chapter: '', filter: 'all', blind: false });
    this.app.openPage(kind, { from: 'jump' });
    return true;
  }

  follow(source) {
    if (source.preview) {
      const backKind = source.preview.from;
      source.leavePreview();
      this.app.openPage(backKind, { from: 'pair' });
      return;
    }
    const candidates = source.companions();
    if (!candidates.length) return;
    const target = this.pages[source.other];
    const saved = target.selection();
    target.preview = { from: source.kind, saved };
    target.setSelection(source.active, candidates[0].i, { search: '', chapter: '', filter: 'all', blind: false });
    this.app.openPage(target.kind, { from: 'pair' });
  }
}

export class AtlasPage {
  constructor(index, kind, template, pagesRoot) {
    this.index = index;
    this.kind = kind;
    this.other = kind === 'gross' ? 'micro' : 'gross';
    this.metaLabel = KIND_LABEL[kind];
    this.book = index.book;
    this.rows = index.rows.filter((row) => row.kind === kind);
    this.by = new Map();
    for (const row of this.rows) {
      if (!this.by.has(row.id)) this.by.set(row.id, []);
      this.by.get(row.id).push(row);
    }
    this.keys = Array.from(this.by.keys()).sort((a, b) => {
      const ca = this.book[a]?.chapter || '';
      const cb = this.book[b]?.chapter || '';
      return chapterSortKey(ca) - chapterSortKey(cb);
    });

    const fragment = template.content.cloneNode(true);
    this.page = fragment.querySelector('.atlas-page');
    this.page.id = `page-${kind}`;
    this.page.dataset.page = kind;
    this.page.dataset.kind = kind;
    pagesRoot.appendChild(fragment);
    this.page = document.getElementById(`page-${kind}`);
    this._collectRefs();
    this._fillStaticLabels();

    this.search = '';
    this.chapter = '';
    this.filter = 'all';
    this.filtered = [];
    this.quizItems = [];
    this.active = null;
    this.current = [];
    this.selectedIndex = 0;
    this.blind = false;
    this.preview = null;

    this.viewer = new ImageViewer(this.refs.viewer, {
      metaEl: null,
      onStateChange: () => this._syncImageAlt()
    });
    this._bind();
    this._buildStaticSelectors();
    this._recomputeFiltered();
    this._renderList();
    this._updateControls();
    if (this.filtered.length) {
      this._applyDisease(this.filtered[0], { blind: false, rowI: null });
    } else {
      this._showNoResults();
    }
  }

  _collectRefs() {
    const q = (selector) => this.page.querySelector(selector);
    this.refs = {
      layout: q('.atlas-layout'),
      side: q('.atlas-side'),
      heading: q('[data-heading]'),
      count: q('[data-count]'),
      search: q('[data-search]'),
      chapter: q('[data-chapter]'),
      filter: q('[data-filter]'),
      list: q('[data-lesion-list]'),
      clearFilter: q('.atlas-clear-filter'),
      caption: q('[data-caption]'),
      randomQuiz: q('[data-action="random-quiz"]'),
      reveal: q('[data-reveal]'),
      title: q('[data-title]'),
      position: q('[data-position]'),
      prev: q('[data-action="prev"]'),
      next: q('[data-action="next"]'),
      viewer: q('[data-viewer]'),
      img: q('.viewer-img'),
      pair: q('[data-pair]'),
      pairHint: q('[data-pair-hint]'),
      evidence: q('[data-evidence]'),
      meta: q('[data-meta]'),
      resetView: q('[data-action="viewer-reset"]'),
      thumbs: q('[data-thumbs]')
    };
  }

  _fillStaticLabels() {
    this.refs.heading.textContent = DIR_LABEL[this.kind];
    this.refs.search.placeholder = SEARCH_HINT[this.kind];
    this.refs.search.setAttribute('aria-label', SEARCH_HINT[this.kind]);
    this.refs.list.setAttribute('aria-label', `${DIR_LABEL[this.kind]}病变列表`);
    this.refs.thumbs.setAttribute('aria-label', `${this.metaLabel}同病变图片缩略图`);
  }

  _buildStaticSelectors() {
    this.refs.chapter.replaceChildren();
    const allChap = document.createElement('option');
    allChap.value = '';
    allChap.textContent = '全部教材章节';
    this.refs.chapter.appendChild(allChap);
    const chapters = Array.from(new Set(this.keys.map((k) => this.book[k]?.chapter).filter(Boolean)))
      .sort((a, b) => chapterSortKey(a) - chapterSortKey(b));
    for (const chapter of chapters) {
      const opt = document.createElement('option');
      opt.value = chapter;
      opt.textContent = chapter;
      this.refs.chapter.appendChild(opt);
    }
    this.refs.filter.replaceChildren();
    const option = (value, label) => {
      const opt = document.createElement('option');
      opt.value = value;
      opt.textContent = label;
      this.refs.filter.appendChild(opt);
      return opt;
    };
    option('all', '全部资料');
    option('quiz', '仅可自测的图片');
    if (this.rows.some((r) => !r.page) && this.rows.some((r) => r.page)) option('exam', '仅考试资料');
    for (const source of Array.from(new Set(this.rows.map((r) => r.source))).sort()) {
      option(`source:${source}`, source);
    }
    if (this.rows.some((r) => (r.note || '').includes('需核对'))) option('verify', '需核对的图片');
    this.refs.chapter.value = '';
    this.refs.filter.value = 'all';
  }

  _bind() {
    const refs = this.refs;
    refs.search.addEventListener('input', () => {
      this.search = refs.search.value;
      this.preview = null;
      this.blind = false;
      this._refreshAfterFilter();
    });
    refs.search.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && this.search) {
        event.preventDefault();
        event.stopPropagation();
        this.search = '';
        refs.search.value = '';
        this.preview = null;
        this.blind = false;
        this._refreshAfterFilter();
      }
    });
    refs.chapter.addEventListener('change', () => {
      this.chapter = refs.chapter.value;
      this.preview = null;
      this.blind = false;
      this._refreshAfterFilter();
    });
    refs.filter.addEventListener('change', () => {
      this.filter = refs.filter.value;
      this.preview = null;
      this.blind = false;
      this._refreshAfterFilter();
    });
    refs.list.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-id]');
      if (!button) return;
      this.index.app.sound?.play('tap');
      this._selectDisease(button.dataset.id);
    });
    refs.thumbs.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-index]');
      if (!button) return;
      const idx = Number(button.dataset.index);
      if (!Number.isInteger(idx) || idx === this.selectedIndex) return;
      this.index.app.sound?.play('tap');
      this._display(idx);
    });
    refs.viewer.addEventListener('click', (event) => {
      if (this.viewer.state !== 'empty' && this.viewer.state !== 'error') return;
      if (event.target.closest('button')) return;
    });
    this.page.addEventListener('click', (event) => {
      const button = event.target.closest('[data-action]');
      if (!button || button.disabled || !this.page.contains(button)) return;
      const action = button.dataset.action;
      if (action === 'random-quiz') {
        this.index.app.sound?.play('tap');
        this.randomQuiz();
      } else if (action === 'toggle-blind') {
        this.toggleBlind();
      } else if (action === 'prev') {
        this.move(-1);
      } else if (action === 'next') {
        this.move(1);
      } else if (action === 'viewer-reset') {
        this.viewer.reset();
      } else if (action === 'clear-filter') {
        this.resetFilters();
      }
    });
    refs.pair.addEventListener('click', () => {
      if (refs.pair.disabled) return;
      this.index.app.sound?.play('tap');
      this.index.follow(this);
    });
  }

  _matches(row) {
    const f = this.filter;
    if (f === 'all') return true;
    if (f === 'quiz') return this._testable(row);
    if (f === 'exam') return Number(row.page) > 0;
    if (f === 'verify') return (row.note || '').includes('需核对');
    if (f.startsWith('source:')) return row.source === f.slice(7);
    return true;
  }

  _testable(row) {
    return row.split !== 'study' && !(row.note || '').includes('需核对');
  }

  _recomputeFiltered() {
    const needle = cleanText(this.search);
    const priority = [];
    const secondary = [];
    for (const id of this.keys) {
      const card = this.book[id] || {};
      if (this.chapter && card.chapter !== this.chapter) continue;
      const rows = this.by.get(id) || [];
      if (!rows.some((row) => this._matches(row))) continue;
      const names = [card.name || id, ...(card.aliases || [])].map(cleanText);
      if (!needle) {
        priority.push(id);
      } else if (names.some((name) => name.includes(needle))) {
        priority.push(id);
      } else if ((card[this.kind] || []).some((point) => cleanText(point).includes(needle))) {
        secondary.push(id);
      }
    }
    if (needle) {
      const score = (id) => {
        const card = this.book[id] || {};
        const names = [card.name || id, ...(card.aliases || [])].map(cleanText);
        if (names.includes(needle)) return 0;
        if (cleanText(card.name || id).includes(needle)) return 1;
        return 2;
      };
      priority.sort((a, b) => score(a) - score(b));
    }
    this.filtered = priority.concat(secondary);
    const matchedRows = [];
    for (const id of this.filtered) {
      for (const row of this.by.get(id) || []) {
        if (this._matches(row)) matchedRows.push(row);
      }
    }
    this.quizItems = matchedRows.filter((row) => this._testable(row));
    this.refs.count.textContent = `${this.filtered.length} 项 · ${matchedRows.length} 张`;
    this.refs.randomQuiz.disabled = this.quizItems.length === 0;
  }

  _renderList() {
    const list = this.refs.list;
    list.replaceChildren();
    if (!this.filtered.length) {
      const empty = document.createElement('li');
      empty.className = 'atlas-list-empty';
      empty.textContent = `没有符合条件的${this.metaLabel}`;
      list.appendChild(empty);
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const id of this.filtered) {
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.id = id;
      button.textContent = this.book[id]?.name || id;
      button.title = this.book[id]?.name || id;
      button.setAttribute('aria-current', id === this.active ? 'true' : 'false');
      button.classList.toggle('is-active', id === this.active);
      li.appendChild(button);
      fragment.appendChild(li);
    }
    list.appendChild(fragment);
  }

  _highlightList() {
    for (const button of this.refs.list.querySelectorAll('button[data-id]')) {
      const active = button.dataset.id === this.active;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-current', active ? 'true' : 'false');
      if (active) {
        const listRect = this.refs.list.getBoundingClientRect();
        const rect = button.getBoundingClientRect();
        if (rect.top < listRect.top) this.refs.list.scrollTop -= (listRect.top - rect.top + 6);
        else if (rect.bottom > listRect.bottom) this.refs.list.scrollTop += (rect.bottom - listRect.bottom + 6);
      }
    }
  }

  _refreshAfterFilter() {
    const previous = this.active;
    const hadNeedle = Boolean(cleanText(this.search));
    this.preview = null;
    this.blind = false;
    this._recomputeFiltered();
    let next = null;
    if (this.filtered.length) {
      next = (!hadNeedle && previous && this.filtered.includes(previous)) ? previous : this.filtered[0];
    }
    this._updateControls();
    if (!next) {
      this.active = null;
      this.current = [];
      this._renderList();
      this._showNoResults();
      return;
    }
    this.active = next;
    this.current = (this.by.get(next) || []).filter((row) => this._matches(row));
    this.selectedIndex = 0;
    this._renderList();
    this._renderThumbs();
    this._display(this.selectedIndex);
  }

  _updateControls() {
    this.refs.search.value = this.search;
    this.refs.chapter.value = this.chapter;
    this.refs.filter.value = this.filter;
    this.refs.randomQuiz.disabled = this.quizItems.length === 0;
  }

  _applyDisease(id, { blind = false, rowI = null } = {}) {
    this.preview = null;
    if (!this.by.has(id)) return;
    this.active = id;
    this.current = (this.by.get(id) || []).filter((row) => this._matches(row));
    this.blind = blind;
    let idx = 0;
    if (rowI !== null && rowI !== undefined) {
      const found = this.current.findIndex((row) => row.i === rowI);
      if (found >= 0) idx = found;
    }
    this.selectedIndex = idx;
    this._highlightList();
    this._renderThumbs();
    this._display(idx);
  }

  _selectDisease(id) {
    if (!this.by.has(id)) return;
    this._applyDisease(id, { blind: false, rowI: null });
  }

  _renderThumbs() {
    const host = this.refs.thumbs;
    host.replaceChildren();
    this.current.forEach((row, idx) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'atlas-thumb';
      button.dataset.index = String(idx);
      button.classList.toggle('is-active', idx === this.selectedIndex);
      button.title = `${row.name || this.book[this.active]?.name || ''}`;
      button.setAttribute('aria-label', `查看第 ${idx + 1} 张图片`);
      button.setAttribute('aria-pressed', idx === this.selectedIndex ? 'true' : 'false');
      const img = document.createElement('img');
      img.src = row.thumb || row.url;
      img.alt = '';
      img.loading = 'lazy';
      img.draggable = false;
      button.appendChild(img);
      host.appendChild(button);
    });
  }

  _highlightThumbs() {
    for (const button of this.refs.thumbs.querySelectorAll('button[data-index]')) {
      const active = Number(button.dataset.index) === this.selectedIndex;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    }
  }

  _currentRow() {
    return this.current[this.selectedIndex] || null;
  }

  _positions() {
    const indexes = [];
    this.current.forEach((row, idx) => {
      if (!this.blind || this._testable(row)) indexes.push(idx);
    });
    return indexes;
  }

  _syncImageAlt() {
    const row = this._currentRow();
    const card = this.book[this.active];
    if (!row || !card) {
      this.refs.img.alt = '';
      return;
    }
    this.refs.img.alt = this.blind ? '自测图片，病名已隐藏' : `图片：${card.name}`;
  }

  _display(index, { record = true } = {}) {
    const row = this.current[index];
    if (!row) return;
    this.selectedIndex = index;
    this.viewer.setItem({ id: `atlas:${row.i}`, name: row.name || this.book[this.active]?.name || '', url: row.url, builtIn: true });
    this._highlightList();
    this._highlightThumbs();
    this._syncUI();
    if (!this.blind && !this.preview && record && this.page.classList.contains('is-active')) {
      this.index.app.recordVisit(row);
    }
  }

  _syncUI() {
    const refs = this.refs;
    const row = this._currentRow();
    const card = this.book[this.active];
    const hasRow = Boolean(row && card);
    refs.layout.classList.toggle('is-blind', this.blind);
    refs.side.hidden = this.blind;
    refs.thumbs.hidden = this.blind;
    refs.reveal.textContent = this.blind ? '查看答案' : '遮住答案';
    refs.reveal.disabled = !hasRow;
    if (!hasRow) return;
    const positions = this._positions();
    refs.prev.disabled = positions.length <= 1;
    refs.next.disabled = positions.length <= 1;
    this._syncImageAlt();
    if (this.blind) {
      refs.caption.textContent = `${this.metaLabel} · 看图自测`;
      refs.title.textContent = '请判断病变并默写依据';
      refs.title.classList.add('is-prompt');
      refs.position.hidden = true;
      refs.position.textContent = '';
      refs.pair.hidden = true;
      refs.pairHint.hidden = true;
      refs.meta.textContent = '滚轮放大，双击复位';
      renderEvidence(refs.evidence, { hide: true });
      return;
    }
    refs.caption.textContent = card.chapter || '';
    refs.title.textContent = card.name || '';
    refs.title.classList.remove('is-prompt');
    refs.position.hidden = false;
    refs.position.textContent = `${this.selectedIndex + 1} / ${this.current.length}`;
    refs.pair.hidden = false;
    refs.pairHint.hidden = false;
    const src = row.source + (row.page ? `  第 ${row.page} 页` : '');
    const stateMap = { study: '仅复习', train: '训练样本', val: '验证样本', test: '留出样本', demo: '演示图谱' };
    let state = stateMap[row.split] || '演示图谱';
    if (this.kind === 'gross' && row.split === 'val') state = '验证后复训';
    refs.meta.textContent = `${src}    ·    ${state}    ·    滚轮放大，拖动平移`;
    renderEvidence(refs.evidence, { card, kind: this.kind, note: row.note || '' });
    this._updatePair();
  }

  companions() {
    if (!this.active) return [];
    const rows = this.index.by.get(this.active) || [];
    return rows.filter((row) => row.kind === this.other && !(row.note || '').includes('需核对'));
  }

  _updatePair() {
    const refs = this.refs;
    if (this.blind) return;
    const otherName = this.other === 'micro' ? '切片' : '大体标本';
    if (this.preview) {
      refs.pair.disabled = false;
      setPairLabel(refs.pair, `返回原${otherName}    ‹`);
      refs.pairHint.textContent = `返回刚才浏览的${otherName}，保留筛选和图片位置。`;
      refs.pair.title = refs.pairHint.textContent;
      return;
    }
    refs.pair.disabled = false;
    if (this.companions().length) {
      setPairLabel(refs.pair, `查看对应${otherName}    ›`);
      refs.pairHint.textContent = '按同一病变配对，未必来自同一病例。';
      refs.pair.title = refs.pairHint.textContent;
      return;
    }
    refs.pair.disabled = true;
    setPairLabel(refs.pair, `查看对应${otherName}`);
    const row = this._currentRow();
    const hasOther = (this.index.by.get(this.active) || []).some((r) => r.kind === this.other);
    if (row && (row.note || '').includes('需核对')) refs.pairHint.textContent = '当前题签需核对，暂不配对。';
    else if (hasOther) refs.pairHint.textContent = `同名${otherName}的题签均需核对，暂不配对。`;
    else refs.pairHint.textContent = `本地未收录该病变的${otherName}。`;
    refs.pair.title = refs.pairHint.textContent;
  }

  _showNoResults() {
    const refs = this.refs;
    this.blind = false;
    this.current = [];
    this.preview = null;
    refs.layout.classList.remove('is-blind');
    refs.side.hidden = false;
    refs.thumbs.hidden = false;
    refs.title.textContent = `没有符合条件的${this.metaLabel}`;
    refs.title.classList.remove('is-prompt');
    refs.caption.textContent = '';
    refs.position.hidden = true;
    refs.position.textContent = '';
    refs.reveal.disabled = true;
    refs.reveal.textContent = '遮住答案';
    refs.prev.disabled = true;
    refs.next.disabled = true;
    refs.pair.hidden = true;
    refs.pairHint.hidden = true;
    refs.meta.textContent = '';
    refs.thumbs.replaceChildren();
    refs.evidence.replaceChildren();
    refs.img.alt = '';
    this.viewer.setItem(null);
  }

  selection() {
    return {
      active: this.active,
      index: this._currentRow()?.i ?? null,
      search: this.search,
      chapter: this.chapter,
      filter: this.filter,
      blind: this.blind
    };
  }

  setSelection(id, rowI = null, { search = '', chapter = '', filter = 'all', blind = false } = {}) {
    this.search = search || '';
    this.chapter = chapter || '';
    this.filter = filter || 'all';
    this.blind = Boolean(blind);
    this._recomputeFiltered();
    this._updateControls();
    if (!this.by.has(id)) {
      this.active = this.filtered[0] || null;
      this._renderList();
      if (!this.active) {
        this.current = [];
        this._showNoResults();
        return;
      }
      id = this.active;
    }
    this.active = id;
    this.current = (this.by.get(id) || []).filter((row) => this._matches(row));
    if (!this.current.length) {
      this.current = (this.by.get(id) || []).slice();
    }
    let idx = 0;
    if (rowI !== null && rowI !== undefined) {
      const found = this.current.findIndex((row) => row.i === rowI);
      if (found >= 0) idx = found;
    }
    this.selectedIndex = idx;
    this._renderList();
    this._renderThumbs();
    this._display(idx, { record: false });
  }

  resetFilters() {
    const previous = this.active;
    this.search = '';
    this.chapter = '';
    this.filter = 'all';
    this.preview = null;
    this.blind = false;
    this._recomputeFiltered();
    this._updateControls();
    let next = this.filtered[0] || null;
    if (previous && this.filtered.includes(previous)) next = previous;
    if (!next) {
      this.active = null;
      this._renderList();
      this._showNoResults();
      return;
    }
    this.active = next;
    this.current = (this.by.get(next) || []).filter((row) => this._matches(row));
    this.selectedIndex = 0;
    this._renderList();
    this._renderThumbs();
    this._display(0);
  }

  toggleBlind() {
    if (!this.active || !this._currentRow()) return;
    this.index.app.sound?.play('tap');
    this.preview = null;
    this.blind = !this.blind;
    this._display(this.selectedIndex);
  }

  randomQuiz() {
    if (!this.quizItems.length) return;
    const pick = this.quizItems[Math.floor(Math.random() * this.quizItems.length)];
    this.preview = null;
    this.active = pick.id;
    this.current = (this.by.get(pick.id) || []).filter((row) => this._matches(row));
    let idx = this.current.findIndex((row) => row.i === pick.i);
    if (idx < 0) idx = 0;
    this.selectedIndex = idx;
    this.blind = true;
    this._highlightList();
    this._renderThumbs();
    this._display(idx, { record: false });
  }

  enterQuiz() {
    this.search = '';
    this.chapter = '';
    this.filter = 'all';
    this.preview = null;
    this.blind = false;
    this._updateControls();
    this._recomputeFiltered();
    this._renderList();
    if (!this.quizItems.length) {
      this.active = null;
      this._showNoResults();
      return;
    }
    this.randomQuiz();
  }

  move(step) {
    const positions = this._positions();
    if (positions.length <= 1) return;
    const at = positions.indexOf(this.selectedIndex);
    const nextPos = at < 0 ? 0 : (at + step + positions.length) % positions.length;
    this.index.app.sound?.play('tap');
    this._display(positions[nextPos]);
  }

  jumpToRow(row) {
    this.preview = null;
    this.setSelection(row.id, row.i, { search: '', chapter: '', filter: 'all', blind: false });
  }

  leavePreview() {
    if (!this.preview) return;
    const saved = this.preview.saved;
    this.preview = null;
    this.setSelection(saved.active, saved.index, {
      search: saved.search,
      chapter: saved.chapter,
      filter: saved.filter,
      blind: saved.blind
    });
  }

  onShow({ resetView = true } = {}) {
    if (!this.active || !this._currentRow()) {
      if (this.filtered.length) this._applyDisease(this.filtered[0]);
      return;
    }
    this._syncUI();
    if (resetView) {
      this._display(this.selectedIndex, { record: !this.blind && !this.preview });
    }
  }

  onLeave() {
    this.leavePreview();
  }
}
