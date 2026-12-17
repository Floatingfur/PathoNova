import { test, expect } from '@playwright/test';
import { openApp, pauseMotion, waitViewer, atlas, ATLAS, BOOK } from './helpers.mjs';

async function info(page) {
  return page.evaluate(() => ({
    viewport: window.innerWidth,
    docWidth: document.documentElement.scrollWidth,
    bodyWidth: document.body.scrollWidth
  }));
}
async function noOverflow(page, label) {
  const i = await info(page);
  expect(i.docWidth, `${label} doc`).toBeLessThanOrEqual(i.viewport + 1);
  expect(i.bodyWidth, `${label} body`).toBeLessThanOrEqual(i.viewport + 1);
}

test('桌面 1340×832：原版尺寸下六个页面无横向溢出，主控件和页脚都在视口内', async ({ page }) => {
  await page.setViewportSize({ width: 1340, height: 832 });
  await openApp(page);
  await noOverflow(page, 'home');
  await pauseMotion(page);
  await page.locator('.star-node[data-star="0"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  await noOverflow(page, 'gross');
  let foot = await page.locator('#page-foot').boundingBox();
  expect(foot.y + foot.height).toBeLessThanOrEqual(833);
  const side = await page.locator('#page-gross .atlas-side').boundingBox();
  expect(side.width).toBeGreaterThan(260);
  expect(side.width).toBeLessThan(320);
  await page.locator('.nav-home').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await page.locator('.star-node[data-star="2"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'recognize');
  await noOverflow(page, 'recognize');
  foot = await page.locator('#page-foot').boundingBox();
  expect(foot.y + foot.height).toBeLessThanOrEqual(833);
  await expect(page.locator('.recognize-viewer-panel')).toBeInViewport();
  await expect(page.locator('.recognize-result-panel')).toBeInViewport();
  await expect(page.locator('[data-recognize-action="pick"]')).toBeInViewport();
  await page.locator('.nav-tab[data-tab="batch"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'batch');
  await noOverflow(page, 'batch');
  await expect(page.locator('.batch-table-panel')).toBeInViewport();
  await expect(page.locator('[data-batch-action="export"]')).toBeInViewport();
  await page.locator('.nav-tab[data-tab="report"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'report');
  await expect(page.locator('#report-body h2')).toHaveText('本地数据与评测');
  await noOverflow(page, 'report');
  foot = await page.locator('#page-foot').boundingBox();
  expect(foot.y + foot.height).toBeLessThanOrEqual(833);
  await expect(page.locator('.report-panel')).toBeInViewport();
});

test('手机 390×844：星图卡片不重叠；图谱堆叠、识别页、批量表与评测可读且不横向溢出', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openApp(page);
  await noOverflow(page, 'mobile home');
  const boxInfo = await page.evaluate(() => ({
    boxes: [...document.querySelectorAll('.star-node')].map((n) => {
      const r = n.getBoundingClientRect();
      return { star: n.dataset.star, left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width };
    }),
    art: getComputedStyle(document.querySelector('.star-art')).backgroundImage,
    viewport: window.innerWidth
  }));
  expect(boxInfo.art).toMatch(/^url\("data:image\/png;base64,/);
  for (const b of boxInfo.boxes) {
    expect(b.left).toBeGreaterThanOrEqual(-1);
    expect(b.right).toBeLessThanOrEqual(boxInfo.viewport + 1);
    expect(b.width).toBeGreaterThan(100);
  }
  for (let i = 0; i < boxInfo.boxes.length; i += 1) {
    for (let j = i + 1; j < boxInfo.boxes.length; j += 1) {
      const a = boxInfo.boxes[i]; const b = boxInfo.boxes[j];
      const overlap = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
      expect(overlap, `cards ${a.star}/${b.star} overlap`).toBe(false);
    }
  }
  const center = boxInfo.boxes.find((b) => b.star === '2');
  const gross = boxInfo.boxes.find((b) => b.star === '0');
  expect(center.top).toBeLessThan(gross.top);
  expect(center.width).toBeGreaterThan(gross.width * 1.7);

  await pauseMotion(page);
  await page.locator('.star-node[data-star="1"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'micro');
  const micro = atlas(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  await noOverflow(page, 'mobile atlas');
  const side = await micro.locator('.atlas-side').boundingBox();
  const main = await micro.locator('.atlas-main').boundingBox();
  expect(side.y + side.height).toBeLessThanOrEqual(main.y + 1);
  const mv = await micro.locator('.atlas-viewer .viewer-viewport').boundingBox();
  expect(mv.width).toBeGreaterThan(330);
  expect(mv.width).toBeLessThanOrEqual(392);
  expect(mv.height).toBeGreaterThanOrEqual(300);
  await expect(micro.locator('[data-action="random-quiz"]')).toBeVisible();
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-title]')).toHaveText('请判断病变并默写依据');
  await expect(micro.locator('.atlas-side')).toBeHidden();
  await noOverflow(page, 'mobile atlas quiz');

  await page.locator('.nav-home').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await page.locator('.star-node[data-star="2"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'recognize');
  await noOverflow(page, 'mobile recognize');
  const vp = await page.locator('#recognize-viewer .viewer-viewport').boundingBox();
  expect(vp.width).toBeGreaterThan(330);
  expect(vp.height).toBeGreaterThanOrEqual(300);
  await expect(page.locator('.recognize-result-panel')).toBeVisible();
  await expect(page.locator('[data-recognize-action="pick"]')).toBeInViewport();

  await page.locator('.nav-tab[data-tab="batch"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'batch');
  await noOverflow(page, 'mobile batch');
  await expect(page.locator('.batch-table-scroll')).toBeVisible();
  const scroll = await page.locator('.batch-table-scroll').boundingBox();
  expect(scroll.width).toBeLessThanOrEqual(390);
  await expect(page.locator('.batch-table-scroll')).toHaveCSS('overflow-x', 'auto');

  await page.locator('.nav-tab[data-tab="report"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'report');
  await expect(page.locator('#report-body h2')).toHaveText('本地数据与评测');
  await expect(page.locator('#page-report')).not.toHaveClass(/page-reveal/);
  await noOverflow(page, 'mobile report');
  const rb = await page.locator('#report-body').boundingBox();
  expect(rb.width).toBeGreaterThan(300);
  expect(rb.width).toBeLessThanOrEqual(390);
});

test('平板 768×900：首页两列卡片与各页无横向溢出', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 900 });
  await openApp(page);
  await noOverflow(page, 'tablet home');
  await pauseMotion(page);
  await page.locator('.star-node[data-star="1"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  await noOverflow(page, 'tablet atlas');
  await page.locator('.nav-tab[data-tab="recognize"]').click();
  await noOverflow(page, 'tablet recognize');
  await page.locator('.nav-tab[data-tab="report"]').click();
  await expect(page.locator('#report-body h2')).toHaveText('本地数据与评测');
  await noOverflow(page, 'tablet report');
});
