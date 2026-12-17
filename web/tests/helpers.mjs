import { expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
export const PROJECT = join(HERE, '..');
export const PUBLIC = join(PROJECT, 'public');
export const FIXTURES = join(HERE, 'fixtures');
export const ATLAS = JSON.parse(readFileSync(join(PUBLIC, 'demo', 'atlas.json'), 'utf8'));
export const BOOK = JSON.parse(readFileSync(join(PUBLIC, 'demo', 'book.json'), 'utf8'));
export const CREDITS = JSON.parse(readFileSync(join(PUBLIC, 'demo', 'credits.json'), 'utf8'));
export const GROSS_ROWS = ATLAS.filter((row) => row.kind === 'gross');
export const MICRO_ROWS = ATLAS.filter((row) => row.kind === 'micro');
export const STAR_ROUTES = ['#/gross', '#/micro', '#/recognize', '#/batch', '#/report', '#/quiz/gross', '#/quiz/micro'];
export const STAR_PAGES = ['gross', 'micro', 'recognize', 'batch', 'report', 'gross', 'micro'];

export const fixture = (name) => join(FIXTURES, name);
export const demoPath = (row) => join(PUBLIC, 'demo', row.file);

export function pairedLesion() {
  const grossIds = new Set(GROSS_ROWS.map((r) => r.id));
  return MICRO_ROWS.find((r) => grossIds.has(r.id)) || null;
}

export function unpairedLesion(kind) {
  const other = kind === 'gross' ? 'micro' : 'gross';
  const otherIds = new Set(ATLAS.filter((r) => r.kind === other).map((r) => r.id));
  return ATLAS.find((r) => r.kind === kind && !otherIds.has(r.id)) || null;
}

export async function openApp(page, hash = '#/') {
  await page.goto(`/${hash}`);
  await page.waitForSelector('#app[data-ready="true"]');
  await page.waitForLoadState('networkidle');
  const parsed = String(hash).replace(/^#\/?/, '');
  let expected = 'home';
  if (parsed.startsWith('quiz/')) expected = parsed.split('/')[1];
  else if (parsed && parsed !== 'home') expected = parsed;
  await expect(page.locator('#app')).toHaveAttribute('data-page', expected);
  await expect(page.locator('#sky')).toBeVisible();
}

export async function pauseMotion(page) {
  if ((await page.locator('#app').getAttribute('data-motion')) === 'on') {
    await page.locator('#motion-toggle').click();
    await expect(page.locator('#app')).toHaveAttribute('data-motion', 'off');
  }
}

export async function goStar(page, index) {
  await pauseMotion(page);
  await page.locator(`.star-node[data-star="${index}"]`).click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', STAR_PAGES[index]);
}

export async function goTab(page, tab) {
  await page.locator(`.nav-tab[data-tab="${tab}"]`).click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', tab);
  await expect(page.locator(`.nav-tab[data-tab="${tab}"]`)).toHaveClass(/is-active/);
}

export async function waitViewer(page, selector) {
  const viewer = page.locator(selector);
  await expect(viewer).toHaveAttribute('data-state', 'image');
  return viewer;
}

export function atlas(page, kind) {
  return page.locator(`#page-${kind}`);
}

export function transformOf(viewerLocator) {
  return viewerLocator.locator('.viewer-img').evaluate((img) => img.style.transform);
}

export async function waitAtlasTitle(page, kind, timeout = 10000) {
  const locator = page.locator(`#page-${kind} [data-title]`);
  await expect(locator).not.toHaveText('', { timeout });
  return locator;
}
