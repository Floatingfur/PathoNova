import { loadImageElement, resolveDisplayUrl } from './files.js';

const MIN_ZOOM = 1;
const MAX_ZOOM = 8;
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

/**
 * Local image viewport: wheel / pinch zoom, drag pan, double-click reset,
 * toolbar and keyboard controls. The image bytes never leave this object.
 */
export class ImageViewer {
  constructor(root, { metaEl = null, emptyEl = null, onStateChange = null, onEmptyActivate = null } = {}) {
    this.root = root;
    this.viewport = root.querySelector('.viewer-viewport');
    this.img = root.querySelector('.viewer-img');
    this.loadingEl = root.querySelector('[data-viewer-loading]');
    this.errorEl = root.querySelector('[data-viewer-error]');
    this.toolbarEl = root.querySelector('[data-viewer-toolbar]');
    this.zoomEl = root.querySelector('[data-viewer-zoom]');
    this.metaEl = metaEl || root.querySelector('[data-viewer-meta]');
    this.emptyEl = emptyEl || root.querySelector('[data-viewer-empty]');
    this.onStateChange = onStateChange;
    this.onEmptyActivate = onEmptyActivate;
    this.defaultMeta = this.metaEl ? this.metaEl.textContent : '';

    this.state = 'empty';
    this.item = null;
    this.token = 0;
    this.scale = 1;
    this.x = 0;
    this.y = 0;
    this.naturalWidth = 0;
    this.naturalHeight = 0;
    this.pointers = new Map();
    this.dragId = null;
    this.pinch = null;

    this._bind();
    this.root.dataset.state = 'empty';
    this._syncOverlays();
    this._updateToolbar();
    if (typeof ResizeObserver !== 'undefined') {
      this._lastViewportSize = '';
      this._resizeObserver = new ResizeObserver(() => {
        const size = `${this.viewport.clientWidth}x${this.viewport.clientHeight}`;
        if (size === this._lastViewportSize) return;
        this._lastViewportSize = size;
        if (this.state === 'image') this.reset();
      });
      this._resizeObserver.observe(this.viewport);
    }
  }

  _bind() {
    const viewport = this.viewport;
    viewport.addEventListener('wheel', (event) => this._onWheel(event), { passive: false });
    viewport.addEventListener('pointerdown', (event) => this._onPointerDown(event));
    viewport.addEventListener('pointermove', (event) => this._onPointerMove(event));
    viewport.addEventListener('pointerup', (event) => this._onPointerUp(event));
    viewport.addEventListener('pointercancel', (event) => this._onPointerUp(event));
    viewport.addEventListener('lostpointercapture', (event) => this._onPointerUp(event));
    viewport.addEventListener('dblclick', (event) => {
      if (this.state !== 'image') return;
      if (event.target.closest && event.target.closest('button')) return;
      event.preventDefault();
      this.reset();
    });
    viewport.addEventListener('keydown', (event) => this._onKeyDown(event));
    viewport.addEventListener('dragstart', (event) => event.preventDefault());
    viewport.addEventListener('click', (event) => {
      if (this.state !== 'empty' && this.state !== 'error') return;
      if (event.target.closest && event.target.closest('button')) return;
      if (typeof this.onEmptyActivate === 'function') this.onEmptyActivate();
    });

    if (this.toolbarEl) {
      this.toolbarEl.addEventListener('click', (event) => {
        const button = event.target.closest('[data-viewer-action]');
        if (!button || button.disabled) return;
        const action = button.dataset.viewerAction;
        if (action === 'zoom-in') this.zoomBy(1.35);
        else if (action === 'zoom-out') this.zoomBy(1 / 1.35);
        else if (action === 'reset') this.reset();
      });
    }
  }

  _setMeta(text) {
    if (this.metaEl) this.metaEl.textContent = text;
  }

  setMeta(text) {
    this.defaultMeta = text;
    if (this.state === 'empty') this._setMeta(text);
  }

  async setItem(item) {
    const token = ++this.token;
    this.item = item || null;
    this.scale = 1;
    this.x = 0;
    this.y = 0;
    this.naturalWidth = 0;
    this.naturalHeight = 0;
    this.pointers.clear();
    this.dragId = null;
    this.pinch = null;
    this.root.classList.remove('is-dragging', 'is-zoomed');
    this.img.removeAttribute('src');
    this.img.alt = '';
    this.img.style.transform = '';

    if (!item) {
      this._setState('empty');
      this._setMeta(this.defaultMeta);
      return;
    }

    this._setState('loading');
    this._setMeta(item.builtIn ? '正在载入示例图片…' : '正在本机解码，图片不会上传…');
    try {
      const url = await resolveDisplayUrl(item);
      const probe = await loadImageElement(url);
      if (token !== this.token) return;
      if (!probe.naturalWidth || !probe.naturalHeight) throw new Error('图片尺寸为空');
      this.naturalWidth = probe.naturalWidth;
      this.naturalHeight = probe.naturalHeight;
      this.img.src = url;
      this.img.alt = `图片：${item.name}`;
      // Let the browser apply the fit layout before the first transform.
      await new Promise((resolve) => requestAnimationFrame(resolve));
      if (token !== this.token) return;
      this.scale = 1;
      this.x = 0;
      this.y = 0;
      this._apply();
      this._setState('image');
      this._setMeta(`${this.naturalWidth} × ${this.naturalHeight} · 滚轮缩放，拖动平移，双击复位`);
    } catch (error) {
      if (token !== this.token) return;
      this._setState('error');
      this._setMeta('文件可能已损坏，或格式暂不支持；可切换到其他图片。');
    }
  }

  _setState(state) {
    this.state = state;
    this.root.dataset.state = state;
    this._syncOverlays();
    this._updateToolbar();
    if (typeof this.onStateChange === 'function') {
      this.onStateChange({
        state,
        item: this.item,
        width: this.naturalWidth,
        height: this.naturalHeight,
        viewer: this
      });
    }
  }

  _syncOverlays() {
    if (this.loadingEl) this.loadingEl.hidden = this.state !== 'loading';
    if (this.errorEl) this.errorEl.hidden = this.state !== 'error';
    if (this.toolbarEl) this.toolbarEl.hidden = this.state !== 'image';
  }

  _updateToolbar() {
    if (!this.toolbarEl) return;
    const out = this.toolbarEl.querySelector('[data-viewer-action="zoom-out"]');
    const into = this.toolbarEl.querySelector('[data-viewer-action="zoom-in"]');
    const reset = this.toolbarEl.querySelector('[data-viewer-action="reset"]');
    const image = this.state === 'image';
    if (out) out.disabled = !image || this.scale <= MIN_ZOOM + 0.004;
    if (into) into.disabled = !image || this.scale >= MAX_ZOOM - 0.004;
    if (reset) reset.disabled = !image || (this.scale <= MIN_ZOOM + 0.004 && Math.abs(this.x) < 0.5 && Math.abs(this.y) < 0.5);
    if (this.zoomEl) this.zoomEl.textContent = `${Math.round(this.scale * 100)}%`;
  }

  _apply() {
    this.img.style.transform = `translate(-50%, -50%) translate(${this.x.toFixed(2)}px, ${this.y.toFixed(2)}px) scale(${this.scale})`;
    this.root.classList.toggle('is-zoomed', this.scale > MIN_ZOOM + 0.004);
    this._updateToolbar();
  }

  _baseSize() {
    const vw = Math.max(1, this.viewport.clientWidth);
    const vh = Math.max(1, this.viewport.clientHeight);
    const fit = Math.min(vw / this.naturalWidth, vh / this.naturalHeight);
    return { vw, vh, baseW: this.naturalWidth * fit, baseH: this.naturalHeight * fit };
  }

  _clampPan() {
    const { vw, vh, baseW, baseH } = this._baseSize();
    const maxX = Math.max(0, (baseW * this.scale - vw) / 2);
    const maxY = Math.max(0, (baseH * this.scale - vh) / 2);
    this.x = clamp(this.x, -maxX, maxX);
    this.y = clamp(this.y, -maxY, maxY);
  }

  zoomTo(targetScale, clientX, clientY) {
    if (this.state !== 'image') return;
    const next = clamp(targetScale, MIN_ZOOM, MAX_ZOOM);
    if (Math.abs(next - this.scale) < 0.0001) return;
    const rect = this.viewport.getBoundingClientRect();
    const cx = (typeof clientX === 'number' ? clientX : rect.left + rect.width / 2) - rect.left;
    const cy = (typeof clientY === 'number' ? clientY : rect.top + rect.height / 2) - rect.top;
    const dx = cx - rect.width / 2;
    const dy = cy - rect.height / 2;
    const ratio = next / this.scale;
    this.x = dx - ratio * (dx - this.x);
    this.y = dy - ratio * (dy - this.y);
    this.scale = next;
    this._clampPan();
    this._apply();
  }

  zoomBy(factor, clientX, clientY) {
    if (this.state !== 'image') return;
    this.zoomTo(this.scale * factor, clientX, clientY);
  }

  panBy(dx, dy) {
    if (this.state !== 'image' || this.scale <= MIN_ZOOM + 0.004) return;
    this.x += dx;
    this.y += dy;
    this._clampPan();
    this._apply();
  }

  reset() {
    if (this.state !== 'image') return;
    this.scale = 1;
    this.x = 0;
    this.y = 0;
    this.root.classList.remove('is-dragging');
    this._apply();
  }

  focusViewport() {
    try { this.viewport.focus({ preventScroll: true }); } catch { this.viewport.focus(); }
  }

  _onWheel(event) {
    if (this.state !== 'image') return;
    event.preventDefault();
    const unit = event.deltaMode === 1 ? 0.05 : event.deltaMode === 2 ? 1 : 0.00145;
    const factor = clamp(Math.exp(-event.deltaY * unit), 0.52, 1.92);
    this.zoomBy(factor, event.clientX, event.clientY);
  }

  _onPointerDown(event) {
    if (this.state !== 'image') return;
    // The zoom toolbar lives inside the viewport; let its own buttons receive clicks.
    if (event.target.closest && event.target.closest('button')) return;
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    if (this.pointers.has(event.pointerId)) return;
    event.preventDefault();
    try { this.viewport.focus({ preventScroll: true }); } catch { /* focus is optional */ }
    try { this.viewport.setPointerCapture(event.pointerId); } catch { /* pointer capture is optional */ }
    this.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (this.pointers.size === 1) {
      this.dragId = event.pointerId;
      this.pinch = null;
      this.root.classList.add('is-dragging');
    } else if (this.pointers.size === 2) {
      this.dragId = null;
      const [a, b] = Array.from(this.pointers.values());
      this.pinch = {
        dist: Math.hypot(a.x - b.x, a.y - b.y),
        cx: (a.x + b.x) / 2,
        cy: (a.y + b.y) / 2
      };
    }
  }

  _onPointerMove(event) {
    if (!this.pointers.has(event.pointerId)) return;
    const previous = this.pointers.get(event.pointerId);
    const currentPoint = { x: event.clientX, y: event.clientY };
    this.pointers.set(event.pointerId, currentPoint);
    if (this.pointers.size >= 2) {
      const [a, b] = Array.from(this.pointers.values());
      const dist = Math.hypot(a.x - b.x, a.y - b.y);
      const cx = (a.x + b.x) / 2;
      const cy = (a.y + b.y) / 2;
      if (this.pinch && this.pinch.dist > 0 && dist > 0) {
        this.panBy(cx - this.pinch.cx, cy - this.pinch.cy);
        this.zoomBy(dist / this.pinch.dist, cx, cy);
      }
      this.pinch = { dist, cx, cy };
      return;
    }
    if (this.dragId === event.pointerId) {
      this.panBy(currentPoint.x - previous.x, currentPoint.y - previous.y);
    }
  }

  _onPointerUp(event) {
    if (!this.pointers.has(event.pointerId)) return;
    this.pointers.delete(event.pointerId);
    try {
      if (this.viewport.hasPointerCapture(event.pointerId)) this.viewport.releasePointerCapture(event.pointerId);
    } catch { /* ignore */ }
    if (this.pointers.size < 2) this.pinch = null;
    if (this.pointers.size === 1) {
      const [remainingId] = this.pointers.keys();
      this.dragId = remainingId;
    } else if (this.pointers.size === 0) {
      this.dragId = null;
      this.root.classList.remove('is-dragging');
    }
  }

  _onKeyDown(event) {
    if (this.state !== 'image') return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const key = event.key;
    if (key === '+' || key === '=') {
      event.preventDefault();
      event.stopPropagation();
      this.zoomBy(1.35);
    } else if (key === '-' || key === '_') {
      event.preventDefault();
      event.stopPropagation();
      this.zoomBy(1 / 1.35);
    } else if (key === '0') {
      event.preventDefault();
      event.stopPropagation();
      this.reset();
    } else if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(key)) {
      // At fit scale, left/right arrows can fall through to album navigation.
      if (this.scale <= MIN_ZOOM + 0.004) return;
      event.preventDefault();
      event.stopPropagation();
      const step = event.shiftKey ? 96 : 44;
      if (key === 'ArrowLeft') this.panBy(step, 0);
      else if (key === 'ArrowRight') this.panBy(-step, 0);
      else if (key === 'ArrowUp') this.panBy(0, step);
      else this.panBy(0, -step);
    }
  }

  destroy() {
    if (this._resizeObserver) this._resizeObserver.disconnect();
  }
}
