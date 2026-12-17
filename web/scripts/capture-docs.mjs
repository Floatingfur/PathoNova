// Capture documentation screenshots of the research-edition demo (requires `npm run serve`).
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const base = process.env.DEMO_URL || 'http://127.0.0.1:4173/';
const docs = join(web, '..', 'docs');
const demo = join(web, 'public', 'demo');
mkdirSync(docs, { recursive: true });

const browser = await chromium.launch({ channel: 'msedge', headless: true });
const pause = async (page) => {
  if ((await page.locator('#app').getAttribute('data-motion')) === 'on') await page.locator('#motion-toggle').click();
};

try {
  const context = await browser.newContext({
    viewport: { width: 1340, height: 832 },
    deviceScaleFactor: 1,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai'
  });
  const page = await context.newPage();
  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForSelector('#app[data-ready="true"]');
  await page.waitForTimeout(900);
  await page.screenshot({ path: join(docs, 'web-demo-home.png') });

  await pause(page);
  await page.locator('.star-node[data-star="1"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'micro');
  await page.waitForFunction(() => document.querySelector('#page-micro [data-viewer]')?.dataset.state === 'image');
  await page.waitForTimeout(750);
  await page.screenshot({ path: join(docs, 'web-demo-atlas.png') });

  await page.locator('#page-micro [data-reveal]').click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(docs, 'web-demo-quiz.png') });
  await page.locator('#page-micro [data-reveal]').click();

  await page.locator('.nav-home').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'home');
  await page.locator('.star-node[data-star="2"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'recognize');
  await page.waitForTimeout(350);
  await page.screenshot({ path: join(docs, 'web-demo-recognize-empty.png') });
  await page.locator('#recognize-file').setInputFiles(join(demo, 'micro_breast_cancer_he.jpg'));
  await page.waitForFunction(() => document.querySelector('[data-recognize-caption]')?.textContent.includes('模型候选'), null, { timeout: 190000 });
  await page.waitForFunction(() => document.querySelector('#recognize-viewer')?.dataset.state === 'image');
  await page.waitForTimeout(600);
  await page.screenshot({ path: join(docs, 'web-demo-recognize.png') });

  await page.locator('.nav-tab[data-tab="batch"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'batch');
  await page.locator('#batch-files').setInputFiles([join(demo, 'micro_breast_cancer_he.jpg'), join(demo, 'micro_normal_ileum_he.jpg')]);
  await page.waitForFunction(() => document.querySelector('[data-batch-status]')?.textContent.startsWith('完成 '), null, { timeout: 190000 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(docs, 'web-demo-batch.png') });

  await page.locator('.nav-tab[data-tab="report"]').click();
  await page.waitForFunction(() => document.querySelector('#app').dataset.page === 'report');
  await page.waitForFunction(() => document.querySelectorAll('#report-body h2').length > 0);
  await page.waitForTimeout(400);
  await page.screenshot({ path: join(docs, 'web-demo-report.png') });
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
  await phone.waitForSelector('#app[data-ready="true"]');
  await phone.waitForTimeout(800);
  await phone.screenshot({ path: join(docs, 'web-demo-mobile.png'), fullPage: true });
  await mobile.close();
  console.log('Captured research-edition screenshots into', docs);
} finally {
  await browser.close();
}
