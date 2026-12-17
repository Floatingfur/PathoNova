// Procedural deep-space star map: no textures, no external assets, no network.

const TAU = Math.PI * 2;
const COORDS = [
  [.242, .307], [.762, .258], [.500, .421], [.666, .704],
  [.331, .723], [.125, .586], [.875, .550]
];
const SPECS = [
  { tint: '#ffce82', depth: .86, base: 86, roll: -.38, tilt: .56, spin: .205, phase: .3 },
  { tint: '#acdfff', depth: .90, base: 92, roll: .25, tilt: .49, spin: -.185, phase: 1.8 },
  { tint: '#bcb2ff', depth: 1.06, base: 180, roll: -.12, tilt: .39, spin: .052, phase: 3.9 },
  { tint: '#7defed', depth: .74, base: 61, roll: .27, tilt: .52, spin: .26, phase: 5.4 },
  { tint: '#c2d6ff', depth: .70, base: 58, roll: -.30, tilt: .61, spin: -.225, phase: 2.6 },
  { tint: '#ffb19a', depth: .66, base: 56, roll: .18, tilt: .55, spin: .235, phase: 4.6 },
  { tint: '#91ceff', depth: .78, base: 62, roll: -.26, tilt: .50, spin: -.245, phase: 1.1 }
];
const SPRITE_DISC_RATIO = .37;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const lerp = (a, b, t) => a + (b - a) * t;
const ease = (t) => { const x = clamp(t, 0, 1); return x * x * (3 - 2 * x); };

function mulberry32(seed) {
  let a = seed >>> 0;
  return function random() {
    a |= 0;
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussian(rng) {
  let u = 0, v = 0;
  while (u === 0) u = rng();
  while (v === 0) v = rng();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(TAU * v);
}

function hexToRgb(hex) {
  const h = hex.replace('#', '');
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}
function rgba(rgb, a) {
  return `rgba(${Math.round(rgb[0])},${Math.round(rgb[1])},${Math.round(rgb[2])},${clamp(a, 0, 1)})`;
}
function mixRgb(a, b, t) {
  return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
}

// Small soft glow stamps are reused for every particle (much faster than a gradient per dot).
const stampCache = new Map();
function glowStamp(rgb) {
  const key = rgb.map((n) => Math.round(n)).join(',');
  if (stampCache.has(key)) return stampCache.get(key);
  const canvas = document.createElement('canvas');
  canvas.width = 48;
  canvas.height = 48;
  const c = canvas.getContext('2d');
  const g = c.createRadialGradient(24, 24, 0, 24, 24, 24);
  g.addColorStop(0, rgba(rgb, 1));
  g.addColorStop(.16, rgba(rgb, .9));
  g.addColorStop(.42, rgba(rgb, .3));
  g.addColorStop(.72, rgba(rgb, .07));
  g.addColorStop(1, rgba(rgb, 0));
  c.fillStyle = g;
  c.fillRect(0, 0, 48, 48);
  stampCache.set(key, canvas);
  return canvas;
}

function makeStarSprite() {
  const c = document.createElement('canvas');
  c.width = c.height = 48;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(24, 24, 0, 24, 24, 23);
  g.addColorStop(0, 'rgba(255,255,255,1)');
  g.addColorStop(.12, 'rgba(233,241,255,.95)');
  g.addColorStop(.3, 'rgba(166,194,255,.36)');
  g.addColorStop(.62, 'rgba(118,154,245,.09)');
  g.addColorStop(1, 'rgba(80,110,230,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 48, 48);
  ctx.strokeStyle = 'rgba(240,246,255,.88)';
  ctx.lineWidth = 1.15;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(24, 12); ctx.lineTo(24, 36);
  ctx.moveTo(12, 24); ctx.lineTo(36, 24);
  ctx.stroke();
  return c;
}

function makeGalaxySprite({ seed, arms, size, tint }) {
  const rng = mulberry32(seed);
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  const cx = size / 2;
  const cy = size / 2;
  const R = size * SPRITE_DISC_RATIO;
  const tintRgb = hexToRgb(tint);
  const veil = [150, 174, 255];
  const armColor = mixRgb(veil, tintRgb, .34);
  const outerColor = mixRgb([72, 88, 222], tintRgb, .30);
  const warmWhite = [255, 238, 216];
  const pureWhite = [250, 251, 255];
  const violet = mixRgb([163, 139, 255], tintRgb, .28);
  const rose = [255, 168, 224];
  const cyan = [152, 233, 255];
  const gold = mixRgb([255, 225, 186], tintRgb, .24);
  const stamp = (rgb, x, y, diameter, alpha) => {
    if (alpha <= .003 || diameter <= .15) return;
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.drawImage(glowStamp(rgb), x - diameter / 2, y - diameter / 2, diameter, diameter);
  };

  ctx.globalCompositeOperation = 'lighter';

  // Broad logarithmic dust arms, soft and low contrast.
  const hazeCount = arms === 3 && R > 300 ? 250 : 180;
  for (let i = 0; i < hazeCount; i += 1) {
    const r = .13 + Math.pow(rng(), .92) * .84;
    const branch = Math.floor(rng() * arms);
    const theta = branch * (TAU / arms) + 3.72 * Math.log(r / .10) + gaussian(rng) * .15;
    const wobble = gaussian(rng) * .05;
    const x = cx + Math.cos(theta) * r * R + gaussian(rng) * R * .014;
    const y = cy + Math.sin(theta) * r * R + gaussian(rng) * R * .014;
    const color = rng() < .56 ? armColor : (rng() < .5 ? outerColor : violet);
    const diameter = R * (.10 + rng() * .16) * (1.04 - r * .25);
    stamp(mixRgb(color, pureWhite, rng() * .16), x, y, diameter, (rng() * .026 + .016) * (1.08 - r * .35) + wobble * .012);
  }
  // Some broad outer halo material and bright inner bulge haze.
  for (let i = 0; i < 48; i += 1) {
    const r = .28 + rng() * .82;
    const theta = rng() * TAU;
    stamp(mixRgb(outerColor, violet, rng()), cx + Math.cos(theta) * r * R, cy + Math.sin(theta) * r * R, R * (.15 + rng() * .18), .016 + rng() * .015);
  }
  for (let i = 0; i < 20; i += 1) {
    const a = rng() * TAU;
    const d = Math.abs(gaussian(rng)) * R * .12;
    stamp(mixRgb(warmWhite, gold, rng() * .45), cx + Math.cos(a) * d, cy + Math.sin(a) * d, R * (.20 + rng() * .17), .035 + rng() * .025);
  }

  // Spiral arm star particles. A clumpy radial sampling keeps arms uneven and alive.
  const starCount = arms === 3 && R > 300 ? 2600 : 1500 + arms * 130;
  const bins = 44;
  const binRadius = [];
  const binBranch = [];
  const binPhase = [];
  for (let b = 0; b < bins; b += 1) {
    binRadius.push(.15 + Math.pow(rng(), .88) * .87);
    binBranch.push(Math.floor(rng() * arms));
    binPhase.push(gaussian(rng) * .11);
  }
  for (let i = 0; i < starCount; i += 1) {
    const bin = Math.floor(rng() * bins);
    const r = clamp(binRadius[bin] + gaussian(rng) * .034, .08, 1.10);
    const branch = binBranch[bin];
    const theta = branch * (TAU / arms) + 3.72 * Math.log(r / .10) + binPhase[bin] + gaussian(rng) * (.055 + .05 / (.3 + r));
    const x = cx + Math.cos(theta) * r * R + gaussian(rng) * R * .007;
    const y = cy + Math.sin(theta) * r * R + gaussian(rng) * R * .007;
    if (r > 1.06) continue;
    const pick = rng();
    let rgb;
    if (pick < .43) rgb = mixRgb(veil, tintRgb, .24 + rng() * .3);
    else if (pick < .67) rgb = mixRgb(pureWhite, armColor, rng() * .45);
    else if (pick < .84) rgb = mixRgb(warmWhite, gold, rng() * .6);
    else if (pick < .945) rgb = violet;
    else rgb = rng() < .55 ? rose : cyan;
    const fade = clamp((1.12 - r) * 1.18, .18, 1);
    const diameter = (rng() < .055 ? 6.4 + rng() * 7.5 : 2.2 + rng() * 3.8) * (size / 768) * (1.06 - r * .22);
    stamp(rgb, x, y, diameter, (rng() * .5 + .28) * fade);
  }

  // Diffuse field stars around the disc (older population).
  for (let i = 0; i < 190; i += 1) {
    const a = rng() * TAU;
    const d = Math.pow(rng(), .6) * R * 1.05;
    const x = cx + Math.cos(a) * d;
    const y = cy + Math.sin(a) * d * .84;
    stamp(rng() < .5 ? outerColor : violet, x, y, 2 + rng() * 4.2, .14 + rng() * .25);
  }

  // Dense, warm central bulge and a bright nucleus.
  const bulgeCount = R > 300 ? 820 : 520;
  for (let i = 0; i < bulgeCount; i += 1) {
    const x = cx + gaussian(rng) * R * .083;
    const y = cy + gaussian(rng) * R * .068;
    const rgb = mixRgb(warmWhite, gold, rng() * .55);
    stamp(rgb, x, y, 2.3 + rng() * 6.2, .30 + rng() * .42);
  }
  for (let i = 0; i < 12; i += 1) {
    const a = rng() * TAU;
    const d = rng() * R * .055;
    stamp(gold, cx + Math.cos(a) * d, cy + Math.sin(a) * d, R * (.14 + rng() * .12), .08 + rng() * .045);
  }
  // A few bright blue-white star-forming knots along the arms.
  const knots = R > 300 ? 22 : 13;
  for (let i = 0; i < knots; i += 1) {
    const r = .28 + rng() * .58;
    const branch = Math.floor(rng() * arms);
    const theta = branch * (TAU / arms) + 3.72 * Math.log(r / .10) + gaussian(rng) * .07;
    const x = cx + Math.cos(theta) * r * R + gaussian(rng) * R * .022;
    const y = cy + Math.sin(theta) * r * R + gaussian(rng) * R * .022;
    stamp(rng() < .55 ? rose : cyan, x, y, R * (.08 + rng() * .055), .12 + rng() * .08);
    stamp(pureWhite, x, y, 6.5 + rng() * 6, .65 + rng() * .26);
  }
  // Sprinkle a handful of crisp foreground stars over the whole sprite.
  for (let i = 0; i < 42; i += 1) {
    const a = rng() * TAU;
    const d = Math.sqrt(rng()) * R * .98;
    stamp(rng() < .35 ? gold : pureWhite, cx + Math.cos(a) * d, cy + Math.sin(a) * d, 4 + rng() * 7, .55 + rng() * .3);
  }
  return canvas;
}

function buildBackground(w, h, dpr) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(w * dpr));
  canvas.height = Math.max(1, Math.round(h * dpr));
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);
  const rng = mulberry32(352);
  const maxDim = Math.max(w, h);

  ctx.fillStyle = '#020412';
  ctx.fillRect(0, 0, w, h);
  const radial = (x, y, r, stops) => {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    for (const [p, color] of stops) g.addColorStop(p, color);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  };
  radial(w * .45, h * .30, maxDim * .68, [[0, 'rgba(31,55,119,.62)'], [.46, 'rgba(23,39,92,.32)'], [1, 'rgba(2,4,18,0)']]);
  radial(w * .90, h * .73, maxDim * .58, [[0, 'rgba(61,42,124,.44)'], [.5, 'rgba(33,29,89,.19)'], [1, 'rgba(2,4,18,0)']]);
  radial(w * .10, h * .73, maxDim * .58, [[0, 'rgba(30,46,93,.42)'], [.55, 'rgba(16,25,60,.19)'], [1, 'rgba(2,4,18,0)']]);
  radial(w * .54, h * .45, maxDim * .45, [[0, 'rgba(74,58,143,.20)'], [.55, 'rgba(30,33,88,.12)'], [1, 'rgba(2,4,18,0)']]);

  const bandY = (u) => h * (.825 - .93 * u + .145 * Math.sin(u * 4.3));
  const bandColors = [[73, 118, 189], [141, 118, 196], [79, 99, 159], [140, 95, 181], [98, 139, 235], [97, 125, 176]];
  ctx.globalCompositeOperation = 'lighter';
  // Soft, cloud-like path of the galactic band.
  for (let i = 0; i < 190; i += 1) {
    const u = rng() * 1.32 - .16;
    const x = u * w;
    const y = bandY(u) + gaussian(rng) * h * .075;
    const color = bandColors[Math.floor(rng() * bandColors.length)];
    const radius = h * (.035 + rng() * .095);
    const g = ctx.createRadialGradient(x, y, 0, x, y, radius);
    g.addColorStop(0, rgba(color, .028 + rng() * .034));
    g.addColorStop(.48, rgba(color, .012 + rng() * .018));
    g.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = g;
    ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
  }
  // Stardust in the band.
  const bandStarColors = [[188, 211, 255], [160, 184, 243], [224, 226, 255], [255, 230, 198], [173, 158, 242]];
  for (let i = 0; i < 4200; i += 1) {
    const u = rng() * 1.3 - .15;
    const x = u * w;
    const y = bandY(u) + gaussian(rng) * h * .078;
    const color = bandStarColors[Math.floor(rng() * bandStarColors.length)];
    const alpha = rng() * .4 + .05;
    const size = rng() < .12 ? 1.35 + rng() * .6 : .55 + rng() * .55;
    ctx.fillStyle = rgba(color, alpha);
    ctx.fillRect(x, y, size, size);
  }
  // A wider field of fainter stars across the whole sky.
  for (let i = 0; i < 830; i += 1) {
    const x = rng() * w;
    const y = rng() * h;
    const color = bandStarColors[Math.floor(rng() * bandStarColors.length)];
    const alpha = rng() * .42 + .06;
    const size = rng() < .08 ? 1.25 + rng() * .6 : .5 + rng() * .55;
    ctx.fillStyle = rgba(color, alpha);
    ctx.fillRect(x, y, size, size);
  }
  ctx.globalCompositeOperation = 'source-over';

  // A few bright, softly glowing stars baked into the distance.
  const brightColors = [[216, 229, 255], [255, 232, 195], [190, 208, 255], [255, 247, 234]];
  for (let i = 0; i < 58; i += 1) {
    const x = rng() * w;
    const y = rng() * h * .94;
    const radius = 5 + Math.pow(rng(), 2.3) * 15;
    const color = brightColors[Math.floor(rng() * brightColors.length)];
    const g = ctx.createRadialGradient(x, y, 0, x, y, radius);
    g.addColorStop(0, rgba(color, .95));
    g.addColorStop(.16, rgba(color, .52));
    g.addColorStop(.4, rgba(color, .12));
    g.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = g;
    ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
    if (radius > 10) {
      ctx.strokeStyle = rgba(color, .26);
      ctx.lineWidth = .75;
      ctx.beginPath();
      ctx.moveTo(x - radius * 1.05, y); ctx.lineTo(x + radius * 1.05, y);
      ctx.moveTo(x, y - radius * 1.05); ctx.lineTo(x, y + radius * 1.05);
      ctx.stroke();
    }
  }
  // Edge vignette to keep the eye in the sky.
  const vignette = ctx.createRadialGradient(w * .5, h * .44, Math.min(w, h) * .26, w * .5, h * .47, Math.max(w, h) * .72);
  vignette.addColorStop(0, 'rgba(1,3,12,0)');
  vignette.addColorStop(.68, 'rgba(1,3,12,.12)');
  vignette.addColorStop(1, 'rgba(1,3,12,.62)');
  ctx.fillStyle = vignette;
  ctx.fillRect(0, 0, w, h);
  return canvas;
}

function makeTwinkleStars() {
  const rng = mulberry32(777);
  const list = [];
  for (let i = 0; i < 118; i += 1) {
    const warm = rng() < .2;
    list.push({
      x: rng(),
      y: rng() * .94,
      size: 4 + Math.pow(rng(), 2.2) * 13,
      base: .28 + rng() * .55,
      phase: rng() * TAU,
      speed: .45 + rng() * 1.3,
      depth: .3 + rng() * .9,
      tint: warm ? '255,224,184' : (rng() < .5 ? '214,229,255' : '177,204,255')
    });
  }
  return list;
}

export class SkyRenderer {
  constructor(canvas, { reducedMotion = false } = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: false });
    this.width = 1;
    this.height = 1;
    this.dpr = 1;
    this.mode = 'home';
    this.motion = !reducedMotion;
    this.reducedMotion = reducedMotion;
    this.hover = -1;
    this.flight = null;
    this.elapsed = 0;
    this.lastTime = 0;
    this.running = false;
    this.raf = 0;
    this.eye = { x: 0, y: 0, tx: 0, ty: 0 };
    this.starSprite = makeStarSprite();
    this.twinkle = makeTwinkleStars();
    this.sprites = SPECS.map((spec, index) => makeGalaxySprite({
      seed: 81 + 31 * index,
      arms: index === 2 ? 3 : 3 + (index % 2),
      size: index === 2 ? 1024 : 768,
      tint: spec.tint
    }));
    this.spriteDataUrls = [];
    this.background = null;
    this._tick = this._tick.bind(this);
    this._onResize = this._onResize.bind(this);
    this._onPointerMove = this._onPointerMove.bind(this);
    this._onPointerLeave = this._onPointerLeave.bind(this);
    this._onVisibility = this._onVisibility.bind(this);
    window.addEventListener('resize', this._onResize, { passive: true });
    window.addEventListener('pointermove', this._onPointerMove, { passive: true });
    document.documentElement.addEventListener('pointerleave', this._onPointerLeave, { passive: true });
    document.addEventListener('visibilitychange', this._onVisibility);
    this._onResize();
  }

  get canAnimate() {
    return this.mode === 'home' && this.motion && !document.hidden;
  }

  get isCompact() {
    return this.width <= 1040;
  }

  spriteDataUrl(index) {
    if (!this.spriteDataUrls[index]) this.spriteDataUrls[index] = this.sprites[index].toDataURL('image/png');
    return this.spriteDataUrls[index];
  }

  _onResize() {
    const w = Math.max(1, window.innerWidth);
    const h = Math.max(1, window.innerHeight);
    const dpr = clamp(window.devicePixelRatio || 1, 1, 2);
    if (w === this.width && h === this.height && dpr === this.dpr && this.background) return;
    this.width = w;
    this.height = h;
    this.dpr = dpr;
    this.canvas.width = Math.max(1, Math.round(w * dpr));
    this.canvas.height = Math.max(1, Math.round(h * dpr));
    this.background = buildBackground(w, h, dpr);
    if (this.mode === 'home') this._drawHome();
    else this._drawPage();
  }

  _onPointerMove(event) {
    if (this.mode !== 'home') return;
    this.eye.tx = clamp(event.clientX / Math.max(1, this.width) - .5, -.5, .5);
    this.eye.ty = clamp(event.clientY / Math.max(1, this.height) - .5, -.5, .5);
    if (!this.running) this._drawHome();
  }

  _onPointerLeave() {
    this.eye.tx = 0;
    this.eye.ty = 0;
    if (this.mode === 'home' && !this.running) this._drawHome();
  }

  _onVisibility() {
    if (document.hidden) {
      this._stopLoop();
    } else if (this.mode === 'home' && this.motion) {
      this._startLoop();
    }
  }

  setMode(mode) {
    this.mode = mode === 'home' ? 'home' : 'page';
    if (this.mode === 'home') {
      if (this.motion) this._startLoop();
      else { this._stopLoop(); this._drawHome(); }
    } else {
      this._stopLoop();
      this.hover = -1;
      this._drawPage();
    }
  }

  setMotion(enabled) {
    this.motion = Boolean(enabled);
    if (this.mode !== 'home') return this.motion;
    if (this.motion) this._startLoop();
    else {
      this._stopLoop();
      this.eye.tx = 0;
      this.eye.ty = 0;
      this._drawHome();
    }
    return this.motion;
  }

  setHover(index) {
    if (this.flight) return;
    const next = Number.isInteger(index) ? index : -1;
    if (next === this.hover) return;
    this.hover = next;
    if (this.mode === 'home' && !this.running) this._drawHome();
  }

  startWarp(index, done) {
    if (!this.canAnimate) {
      if (typeof done === 'function') done();
      return false;
    }
    this.hover = -1;
    this.flight = { index, t: 0, duration: 1.08, done };
    this._startLoop();
    return true;
  }

  _startLoop() {
    if (this.running || this.mode !== 'home' || !this.motion || document.hidden) return;
    this.running = true;
    this.lastTime = performance.now();
    this.raf = requestAnimationFrame(this._tick);
  }

  _stopLoop() {
    this.running = false;
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  _tick(now) {
    if (!this.running) return;
    const dt = clamp((now - this.lastTime) / 1000, 0, .05);
    this.lastTime = now;
    this.elapsed += dt;
    const smoothing = 1 - Math.pow(.001, dt);
    this.eye.x += (this.eye.tx - this.eye.x) * smoothing;
    this.eye.y += (this.eye.ty - this.eye.y) * smoothing;
    let finished = null;
    if (this.flight) {
      this.flight.t += dt;
      if (this.flight.t >= this.flight.duration) {
        this.flight.t = this.flight.duration;
        finished = this.flight.done;
      }
    }
    this._drawHome();
    if (finished) {
      this.flight = null;
      if (typeof finished === 'function') finished();
    }
    if (this.running) this.raf = requestAnimationFrame(this._tick);
  }

  _anchors() {
    const ex = this.eye.x * 19;
    const ey = this.eye.y * 12;
    return COORDS.map(([x, y], i) => ({
      x: x * this.width + ex * SPECS[i].depth,
      y: y * this.height + ey * SPECS[i].depth
    }));
  }

  _radius(index, anchors) {
    const spec = SPECS[index];
    if (this.isCompact) {
      const base = index === 2 ? 170 : index < 2 ? 94 : 72;
      return base * clamp(Math.min(this.width / 700, this.height / 800), .78, 1.25);
    }
    const scale = clamp(Math.min(this.width / 1280, this.height / 800), .76, 1.26);
    let r = spec.base * scale;
    if (!this.flight && this.hover === index) r *= 1.115;
    return r;
  }

  _course(start, end, u) {
    const dx = start.x - end.x;
    const dy = start.y - end.y;
    const tangent = { x: -dy, y: dx };
    const b = { x: start.x + tangent.x * .52, y: start.y + tangent.y * .52 };
    const c = { x: end.x + tangent.x * .44, y: end.y + tangent.y * .44 };
    const k = 1 - u;
    const k2 = k * k;
    const u2 = u * u;
    return {
      x: start.x * k2 * k + 3 * b.x * k2 * u + 3 * c.x * k * u2 + end.x * u2 * u,
      y: start.y * k2 * k + 3 * b.y * k2 * u + 3 * c.y * k * u2 + end.y * u2 * u
    };
  }

  _drawBackgroundParallax(ox, oy) {
    const ctx = this.ctx;
    ctx.drawImage(this.background, -8 + ox, -6 + oy, this.width + 16, this.height + 12);
  }

  _drawOrbits(t, anchors, dim = 1) {
    const ctx = this.ctx;
    const w = this.width;
    const h = this.height;
    const center = anchors[2];
    // Orbital ellipses around the central galaxy.
    for (let j = 0; j < 2; j += 1) {
      ctx.save();
      ctx.translate(center.x, center.y);
      ctx.rotate((-14 + 31 * j) * Math.PI / 180);
      ctx.strokeStyle = `rgba(175,198,255,${(j === 0 ? .145 : .06) * dim})`;
      ctx.lineWidth = .8;
      const rx = w * (.365 + .03 * j);
      const ry = h * (.235 + .019 * j);
      ctx.beginPath();
      ctx.ellipse(0, 0, rx, ry, 0, 0, TAU);
      ctx.stroke();
      // Bright little waypoints moving slowly along the orbit.
      for (let i = 0; i < 6; i += 1) {
        const f = t * (.038 + j * .016) * (j === 0 ? 1 : -.72) + i * 1.047 + j * 2.07;
        const x = Math.cos(f) * rx;
        const y = Math.sin(f) * ry;
        ctx.globalAlpha = .72 * dim;
        ctx.drawImage(this.starSprite, x - 6, y - 6, 12, 12);
      }
      ctx.restore();
    }
    // Fine partial arcs near each satellite.
    if (this.isCompact) return;
    const scale = clamp(Math.min(w / 1280, h / 800), .76, 1.26);
    for (let i = 0; i < anchors.length; i += 1) {
      if (i === 2) continue;
      const a = anchors[i];
      const radius = 61 * scale * (i < 2 ? 1.25 : .92) * (this.hover === i ? 1.12 : 1);
      ctx.save();
      ctx.translate(a.x, a.y);
      ctx.rotate((i % 2 ? 15 : -29) * Math.PI / 180);
      ctx.strokeStyle = `rgba(211,218,251,${.22 * dim})`;
      ctx.lineWidth = .85;
      const start = t * .055 * (i % 2 ? -1 : 1) + i * 1.08;
      ctx.beginPath();
      ctx.ellipse(0, 0, radius * 1.36, radius * .8, 0, start, start + 2.45);
      ctx.stroke();
      ctx.restore();
    }
  }

  _drawGalaxy(ctx, index, x, y, radius, alpha, t, flightU = 0) {
    const spec = SPECS[index];
    const sprite = this.sprites[index];
    const half = radius / SPRITE_DISC_RATIO;
    const tintRgb = hexToRgb(spec.tint);
    const hovered = index === this.hover && !this.flight;

    // Soft tinted nebula around the disc.
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(spec.roll + Math.sin(t * .17 + spec.phase) * .016);
    ctx.scale(1, spec.tilt + Math.sin(t * .27 + spec.phase) * .022);
    const glowRadius = radius * 2.15;
    const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, glowRadius);
    glow.addColorStop(0, rgba(tintRgb, .12 * alpha));
    glow.addColorStop(.38, rgba(tintRgb, .065 * alpha));
    glow.addColorStop(.72, rgba(tintRgb, .018 * alpha));
    glow.addColorStop(1, rgba(tintRgb, 0));
    ctx.globalCompositeOperation = 'lighter';
    ctx.fillStyle = glow;
    ctx.fillRect(-glowRadius, -glowRadius, glowRadius * 2, glowRadius * 2);
    ctx.restore();

    // Rotate in the disc plane, then flatten by inclination, then roll.
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(spec.roll + Math.sin(t * .17 + spec.phase) * .016);
    ctx.scale(1, spec.tilt + Math.sin(t * .27 + spec.phase) * .022);
    ctx.rotate(spec.phase + spec.spin * t);
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = alpha;
    ctx.drawImage(sprite, -half, -half, half * 2, half * 2);
    ctx.restore();

    // A crisp, luminous core drawn at native resolution.
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(spec.roll);
    ctx.scale(1, spec.tilt);
    ctx.globalCompositeOperation = 'lighter';
    const coreR = radius * (.34 + flightU * .08);
    const core = ctx.createRadialGradient(0, 0, 0, 0, 0, coreR);
    core.addColorStop(0, `rgba(255,253,247,${.92 * alpha})`);
    core.addColorStop(.11, `rgba(255,247,231,${.58 * alpha})`);
    core.addColorStop(.3, rgba(mixRgb(tintRgb, [255, 240, 224], .58), .19 * alpha));
    core.addColorStop(.7, rgba(tintRgb, .038 * alpha));
    core.addColorStop(1, rgba(tintRgb, 0));
    ctx.fillStyle = core;
    ctx.fillRect(-coreR, -coreR, coreR * 2, coreR * 2);
    ctx.restore();

    // Fine orbit rings appear under the hovered or focused galaxy.
    if (hovered) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(spec.roll);
      ctx.scale(1, spec.tilt);
      ctx.globalCompositeOperation = 'source-over';
      ctx.strokeStyle = rgba(tintRgb, .63);
      ctx.lineWidth = 1.05;
      ctx.beginPath();
      ctx.ellipse(0, 0, radius * 1.2, radius * 1.2, 0, t * .22, t * .22 + 3.65);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(255,250,238,.5)';
      ctx.beginPath();
      ctx.ellipse(0, 0, radius * 1.32, radius * 1.32, 0, -t * .16, -t * .16 + 1.1);
      ctx.stroke();
      ctx.restore();
    }
  }

  _drawFlight(t, anchors) {
    const ctx = this.ctx;
    const flight = this.flight;
    const u = clamp(flight.t / flight.duration, 0, 1);
    const eased = ease(u);
    const index = flight.index;
    const start = anchors[index];
    const end = anchors[2];
    const tintRgb = hexToRgb(SPECS[index].tint);
    const position = this._course(start, end, eased);
    const title = ['大体标本', '病理切片', '单图浏览', '双图对照', '使用指南', '大体自测', '切片自测'][index];

    // Stardust stream: particles chase the moving star along the same arc.
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (let j = 0; j < 116; j += 1) {
      const a = j / 116;
      const k = u - .43 * a;
      if (k <= 0) continue;
      const pos = this._course(start, end, ease(k));
      const phase = a * 43 + u * 3.6;
      const spread = Math.sin(a * Math.PI) * 25 * (1 - .58 * eased);
      const px = pos.x + Math.cos(phase) * spread;
      const py = pos.y + Math.sin(phase) * spread;
      const alpha = (1 - a) * .94 * Math.sin(Math.PI * Math.min(1, u / .94));
      const diameter = (2.6 - a * 1.65) * 12;
      ctx.globalAlpha = clamp(alpha, 0, 1);
      ctx.drawImage(glowStamp(tintRgb), px - diameter / 2, py - diameter / 2, diameter, diameter);
    }
    // A bright moving head and expanding arrival ring.
    ctx.globalAlpha = 1 - ease((u - .88) / .12);
    ctx.drawImage(glowStamp([255, 250, 236]), position.x - 32, position.y - 32, 64, 64);
    ctx.drawImage(glowStamp(tintRgb), position.x - 52, position.y - 52, 104, 104);
    if (u > .78) {
      const k = ease((u - .78) / .22);
      ctx.globalAlpha = 1;
      ctx.strokeStyle = `rgba(237,232,255,${(1 - k) * .92})`;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(end.x, end.y, 18 + k * 144, 0, TAU);
      ctx.stroke();
      const haloRadius = 78 + k * 170;
      const halo = ctx.createRadialGradient(end.x, end.y, 0, end.x, end.y, haloRadius);
      halo.addColorStop(0, `rgba(227,218,255,${.42 * (1 - k)})`);
      halo.addColorStop(.35, `rgba(163,173,255,${.16 * (1 - k)})`);
      halo.addColorStop(1, 'rgba(120,130,255,0)');
      ctx.fillStyle = halo;
      ctx.fillRect(end.x - haloRadius, end.y - haloRadius, haloRadius * 2, haloRadius * 2);
    }
    ctx.restore();
    return { position, title, u };
  }

  _drawMeteor(t) {
    const cycle = t % 12.6;
    if (cycle < .35 || cycle > 2.05) return;
    const u = (cycle - .35) / 1.7;
    const ctx = this.ctx;
    const x = (.77 - u * .43) * this.width;
    const y = (.02 + u * .35) * this.height;
    const tx = x + this.width * .12;
    const ty = y - this.height * .098;
    const opacity = Math.sin(Math.PI * u);
    const grad = ctx.createLinearGradient(x, y, tx, ty);
    grad.addColorStop(0, `rgba(254,249,223,${.88 * opacity})`);
    grad.addColorStop(1, 'rgba(165,213,255,0)');
    ctx.save();
    ctx.strokeStyle = grad;
    ctx.lineWidth = 1.35;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(tx, ty);
    ctx.stroke();
    ctx.restore();
  }

  _drawHome() {
    const ctx = this.ctx;
    const w = this.width;
    const h = this.height;
    const t = this.elapsed;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = 'source-over';
    this._drawBackgroundParallax(this.eye.x * 9 + Math.sin(t * .21) * 2, this.eye.y * 6 + Math.cos(t * .27) * 1.3);

    // Twinkling foreground stars.
    ctx.globalCompositeOperation = 'lighter';
    const starSpan = Math.max(w, h);
    for (const star of this.twinkle) {
      const x = star.x * w + this.eye.x * 22 * star.depth;
      const y = star.y * h + this.eye.y * 14 * star.depth;
      const alpha = star.base * (.62 + .38 * Math.sin(t * star.speed + star.phase));
      const diameter = star.size * clamp(starSpan / 1280, .8, 1.3);
      ctx.globalAlpha = clamp(alpha, 0, 1);
      ctx.drawImage(this.starSprite, x - diameter / 2, y - diameter / 2, diameter, diameter);
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = 'source-over';

    const anchors = this._anchors();
    const compact = this.isCompact;
    const flight = this.flight;
    const flightU = flight ? clamp(flight.t / flight.duration, 0, 1) : 0;
    const eased = ease(flightU);
    this._drawOrbits(t, anchors, compact ? .55 : 1);

    // Draw from the outer satellites toward the bright core.
    const order = [5, 6, 4, 3, 0, 1, 2];
    let targetPosition = null;
    for (const i of order) {
      const a = anchors[i];
      let x = a.x;
      let y = a.y;
      let radius = this._radius(i, anchors);
      let alpha = compact ? .47 : .97;
      let localFlight = 0;
      if (flight) {
        if (i === flight.index) {
          targetPosition = this._course(a, anchors[2], eased);
          x = targetPosition.x;
          y = targetPosition.y;
          localFlight = eased;
          radius *= 1 - .68 * eased;
          alpha = .94 * (1 - ease((flightU - .88) / .13));
        } else if (i === 2) {
          radius *= 1 + .2 * eased;
          alpha *= 1 + .23 * eased;
        } else {
          alpha *= 1 - .8 * ease(clamp(flightU * 2.2, 0, 1));
        }
      }
      if (radius <= .5 || alpha <= .005) continue;
      this._drawGalaxy(ctx, i, x, y, radius, alpha, t, localFlight);
    }
    if (flight) this._drawFlight(t, anchors);
    this._drawMeteor(t);
  }

  _drawPage() {
    const ctx = this.ctx;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = 'source-over';
    ctx.drawImage(this.background, 0, 0, this.width, this.height);
    const overlay = ctx.createLinearGradient(0, 0, this.width, this.height);
    overlay.addColorStop(0, 'rgba(3,6,20,.44)');
    overlay.addColorStop(.5, 'rgba(4,8,25,.34)');
    overlay.addColorStop(1, 'rgba(3,5,17,.48)');
    ctx.fillStyle = overlay;
    ctx.fillRect(0, 0, this.width, this.height);
  }
}
