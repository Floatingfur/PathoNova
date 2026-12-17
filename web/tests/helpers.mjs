import { expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
export const PROJECT = join(HERE, '..');
export const FIXTURES = join(HERE, 'fixtures');
export const MANIFEST = JSON.parse(readFileSync(join(PROJECT, 'public', 'demo', 'credits.json'), 'utf8'));
export const GROSS_DEMOS = MANIFEST.filter((entry) => entry.kind === 'gross');
export const MICRO_DEMOS = MANIFEST.filter((entry) => entry.kind === 'micro');
export const DISPLAY = (entry) => entry.displayName || entry.file;

export const fixture = (name) => join(FIXTURES, name);

export async function openApp(page, hash = '#/') {
  await page.goto(`/${hash}`);
  await page.waitForSelector('#app[data-ready="true"]');
  await page.waitForLoadState('networkidle');
  await expect(page.locator('#app')).toHaveAttribute('data-page', hash.startsWith('#/quiz') ? hash.split('/')[2] : (hash === '#/' || hash === '' ? 'home' : hash.replace('#/', '')));
  await page.waitForFunction(() => {
    const root = document.querySelector('#sky');
    return Boolean(root && root.width > 0);
  });
}

export async function pauseMotion(page) {
  const app = page.locator('#app');
  if ((await app.getAttribute('data-motion')) === 'on') {
    await page.locator('#motion-toggle').click();
    await expect(app).toHaveAttribute('data-motion', 'off');
  }
}

export async function waitViewer(page, selector) {
  const viewer = page.locator(selector);
  await expect(viewer).toHaveAttribute('data-state', 'image');
  return viewer;
}

export async function goStar(page, index) {
  await pauseMotion(page);
  await page.locator(`.star-node[data-star="${index}"]`).click();
}

export async function goTab(page, tab) {
  await page.locator(`.nav-tab[data-tab="${tab}"]`).click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', tab);
  await expect(page.locator(`.nav-tab[data-tab="${tab}"]`)).toHaveClass(/is-active/);
}

export function album(page, kind) {
  return page.locator(`#page-${kind}`);
}

export async function activeRowId(page, kind) {
  return page.locator(`#page-${kind} .file-row.is-active`).getAttribute('data-id');
}

export function viewerTransform(viewerLocator) {
  return viewerLocator.locator('.viewer-img').evaluate((img) => img.style.transform);
}

export async function readZoom(viewerLocator) {
  return viewerLocator.locator('[data-viewer-zoom]').textContent();
}

/** Dispatch a synthetic local-file drop without touching the network. */
export async function dropLocalFiles(page, selector, files) {
  const payload = [];
  for (const file of files) {
    const bytes = readFileSync(file.path);
    payload.push({ name: file.name, type: file.type || 'application/octet-stream', base64: bytes.toString('base64') });
  }
  const dataTransfer = await page.evaluateHandle((items) => {
    const dt = new DataTransfer();
    for (const item of items) {
      const raw = atob(item.base64);
      const bytes = new Uint8Array(raw.length);
      for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
      dt.items.add(new File([bytes], item.name, { type: item.type, lastModified: Date.now() }));
    }
    return dt;
  }, payload);
  const target = page.locator(selector);
  await target.dispatchEvent('dragenter', { dataTransfer });
  await target.dispatchEvent('dragover', { dataTransfer });
  await target.dispatchEvent('drop', { dataTransfer });
  await dataTransfer.dispose();
}
