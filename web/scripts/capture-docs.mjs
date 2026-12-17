// Capture the documentation screenshots from the final demo (requires `npm run serve`).
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';

const base = process.env.DEMO_URL || 'http://127.0.0.1:4173/';
const docs = join(import.meta.dirname, '..', '..', 'docs');
mkdirSync(docs, { recursive: true });

const browser = await chromium.launch({ channel: 'msedge', headless: true });

async function settleDemoImages(page) {
  await page.waitForSelector('#app[data-ready="true"]');
  await page.waitForFunction(() => [...document.querySelectorAll('.viewer')].length === 5
    && [...document.querySelectorAll('.viewer')].every((viewer) => viewer.dataset.state === 'image'));
}

try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai'
  });
  const page = await context.newPage();
  await page.goto(base, { waitUntil: 'networkidle' });
  await settleDemoImages(page);
  await page.waitForTimeout(850);
  await page.screenshot({ path: join(docs, 'web-demo-home.png') });

  // Pause the starfield for deterministic captures and instant page changes.
  await page.locator('#motion-toggle').click();
  await page.locator('.star-node[data-star="5"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'gross');
  await page.waitForTimeout(800);
  await page.screenshot({ path: join(docs, 'web-demo-album.png') });

  await page.locator('.nav-home').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'home');
  await page.locator('.star-node[data-star="3"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'double');
  await page.waitForTimeout(800);
  await page.screenshot({ path: join(docs, 'web-demo-double.png') });

  await page.locator('.nav-tab[data-tab="guide"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'guide');
  await page.waitForTimeout(550);
  await page.screenshot({ path: join(docs, 'web-demo-guide.png') });
  await context.close();

  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai'
  });
  const phone = await mobile.newPage();
  await phone.goto(base, { waitUntil: 'networkidle' });
  await settleDemoImages(phone);
  await phone.waitForTimeout(700);
  await phone.screenshot({ path: join(docs, 'web-demo-mobile.png'), fullPage: true });
  await mobile.close();
  console.log('Captured demo screenshots into', docs);
} finally {
  await browser.close();
}
