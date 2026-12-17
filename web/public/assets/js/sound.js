// Original PathoNova UI cues, bundled locally. Only the sound preference is stored.
export const SOUND_STORAGE_KEY = 'pathonova-demo:sound';
const SOUND_NAMES = ['star0', 'star1', 'star2', 'star3', 'star4', 'star5', 'star6', 'open', 'home', 'tap', 'tab'];

function readPreference() {
  try {
    const raw = window.localStorage.getItem(SOUND_STORAGE_KEY);
    if (raw === '0' || raw === 'off') return false;
  } catch { /* storage may be disabled; stay session-only */ }
  return true;
}

function writePreference(enabled) {
  try { window.localStorage.setItem(SOUND_STORAGE_KEY, enabled ? '1' : '0'); } catch { /* no-op */ }
}

export class SoundBank {
  constructor(base = './assets/sounds/') {
    this.enabled = readPreference();
    this.effects = new Map();
    this.storageAvailable = true;
    if (typeof Audio === 'undefined') return;
    for (const name of SOUND_NAMES) {
      try {
        const audio = new Audio(`${base}${name}.wav`);
        audio.preload = 'auto';
        audio.volume = 0.78;
        this.effects.set(name, audio);
      } catch { /* audio is optional */ }
    }
  }

  play(name) {
    if (!this.enabled) return false;
    const audio = this.effects.get(name);
    if (!audio) return false;
    // Do not restart a ringing voice during a burst of clicks.
    if (!audio.paused && !audio.ended) return false;
    try {
      audio.currentTime = 0;
      const pending = audio.play();
      if (pending && typeof pending.catch === 'function') pending.catch(() => {});
      return true;
    } catch {
      return false;
    }
  }

  stopAll() {
    for (const audio of this.effects.values()) {
      try {
        if (!audio.paused) audio.pause();
        audio.currentTime = 0;
      } catch { /* ignore */ }
    }
  }

  setEnabled(enabled, { persist = true, cue = false } = {}) {
    this.enabled = Boolean(enabled);
    if (persist) writePreference(this.enabled);
    if (!this.enabled) this.stopAll();
    else if (cue) this.play('tab');
  }

  toggle() {
    this.setEnabled(!this.enabled, { cue: true });
    return this.enabled;
  }
}
