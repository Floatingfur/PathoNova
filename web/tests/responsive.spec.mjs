import { test, expect } from '@playwright/test';
import { openApp, pauseMotion, waitViewer, album } from './helpers.mjs';

async function overflowInfo(page) {
  return page.evaluate(() => ({
    viewport: window.innerWidth,
    docWidth: document.documentElement.scrollWidth,
    bodyWidth: document.body.scrollWidth
  }));
}

async function expectNoHorizontalOverflow(page, label) {
  const info = await overflowInfo(page);
  expect(info.docWidth, `${label} document scrollWidth`).toBeLessThanOrEqual(info.viewport + 1);
  expect(info.bodyWidth, `${label} body scrollWidth`).toBeLessThanOrEqual(info.viewport + 1);
}

test('桌面 1280×800：六大页面无横向溢出且主控件可见', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await openApp(page);
  await expectNoHorizontalOverflow(page, 'home 1280');
  await pauseMotion(page);
  const routes = [
    [0, 'gross'], [1, 'micro'], [2, 'single'], [3, 'double'], [4, 'guide']
  ];
  for (const [index, route] of routes) {
    await page.locator(`.star-node[data-star="${index}"]`).click();
    await expect(page.locator('#app')).toHaveAttribute('data-page', route);
    if (route === 'gross' || route === 'micro') {
      await waitViewer(page, `#page-${route} [data-viewer]`);
      await expect(page.locator(`#page-${route} .album-main`)).toBeInViewport();
    } else if (route === 'single') {
      await waitViewer(page, '#single-viewer');
      await expect(page.locator('#page-single .viewer-toolbar')).toBeInViewport();
    } else if (route === 'double') {
      await waitViewer(page, '#double-viewer-0');
      await waitViewer(page, '#double-viewer-1');
      await expect(page.locator('#page-double [data-pane="1"] .viewer-toolbar')).toBeInViewport();
    } else {
      await expect(page.locator('#guide-heading')).toBeInViewport();
    }
    await expectNoHorizontalOverflow(page, `${route} 1280`);
    // Footer remains inside the viewport on a laptop-height screen for core work pages.
    if (entryIsWorkPage(route)) {
      const foot = await page.locator('#page-foot').boundingBox();
      expect(foot.y + foot.height, `${route} footer fits 800px height`).toBeLessThanOrEqual(801);
    }
    await page.locator('.nav-home').click();
    await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  }
});

function entryIsWorkPage(route) {
  return ['gross', 'micro', 'single', 'double'].includes(route);
}

test('手机 390×844：星图变为不重叠卡片，相册堆叠、查看器与指南均可用且不溢出', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openApp(page);
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect(page.locator('.star-node')).toHaveCount(7);
  await expectNoHorizontalOverflow(page, 'mobile home');

  const info = await page.evaluate(() => {
    const boxes = [...document.querySelectorAll('.star-node')].map((node) => {
      const rect = node.getBoundingClientRect();
      return { star: node.dataset.star, left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height };
    });
    const art = document.querySelector('.star-art');
    return {
      boxes,
      artBackground: art ? getComputedStyle(art).backgroundImage : '',
      viewport: window.innerWidth,
      wordmark: document.querySelector('.wordmark').getBoundingClientRect().toJSON()
    };
  });
  expect(info.artBackground).toMatch(/^url\("data:image\/png;base64,/);
  expect(info.wordmark.left).toBeGreaterThanOrEqual(0);
  expect(info.wordmark.right).toBeLessThanOrEqual(info.viewport + 1);
  for (const box of info.boxes) {
    expect(box.width, `star ${box.star} width`).toBeGreaterThan(100);
    expect(box.left, `star ${box.star} left`).toBeGreaterThanOrEqual(-1);
    expect(box.right, `star ${box.star} right`).toBeLessThanOrEqual(info.viewport + 1);
  }
  for (let i = 0; i < info.boxes.length; i += 1) {
    for (let j = i + 1; j < info.boxes.length; j += 1) {
      const a = info.boxes[i];
      const b = info.boxes[j];
      const overlapW = Math.min(a.right, b.right) - Math.max(a.left, b.left);
      const overlapH = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      expect(overlapW > 1 && overlapH > 1, `star cards ${a.star} and ${b.star} overlap`).toBe(false);
    }
  }
  // Center entry (single view) is the first full-width feature card.
  const center = info.boxes.find((box) => box.star === '2');
  const gross = info.boxes.find((box) => box.star === '0');
  expect(center.top).toBeLessThan(gross.top);
  expect(center.width).toBeGreaterThan(gross.width * 1.7);

  await page.locator('#motion-toggle').click();
  await expect(page.locator('#app')).toHaveAttribute('data-motion', 'off');
  await page.locator('.star-node[data-star="1"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'micro');
  const micro = album(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  await expect(micro.locator('[data-reveal]')).toBeVisible();
  await expect(micro.locator('[data-action="random-quiz"]')).toBeVisible();
  await expect(micro.locator('[data-search]')).toBeVisible();
  await expectNoHorizontalOverflow(page, 'mobile album');
  const sideBox = await micro.locator('.album-side').boundingBox();
  const mainBox = await micro.locator('.album-main').boundingBox();
  expect(sideBox.y + sideBox.height).toBeLessThanOrEqual(mainBox.y + 1);
  const albumViewer = await micro.locator('.album-viewer .viewer-viewport').boundingBox();
  expect(albumViewer.width).toBeGreaterThan(330);
  expect(albumViewer.width).toBeLessThanOrEqual(390);
  expect(albumViewer.height).toBeGreaterThanOrEqual(300);

  // Self-test controls still fit and operate on a phone width.
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-testing-banner]')).toBeVisible();
  await expect(micro.locator('[data-title]')).toHaveText('想好答案后，查看文件名');
  await expect(micro.locator('[data-reveal]')).toHaveText('显示文件名');
  await expectNoHorizontalOverflow(page, 'mobile quiz');
  await micro.locator('.side-actions [data-action="reset-filter"]').click();
  await expect(micro.locator('[data-search]')).toBeVisible();

  await page.locator('.nav-home').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await page.locator('#start-btn').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'single');
  await waitViewer(page, '#single-viewer');
  await expectNoHorizontalOverflow(page, 'mobile single');
  const singleViewer = await page.locator('#single-viewer .viewer-viewport').boundingBox();
  expect(singleViewer.width).toBeGreaterThan(340);
  expect(singleViewer.height).toBeGreaterThanOrEqual(330);
  await expect(page.locator('#single-viewer .viewer-toolbar')).toBeVisible();
  await page.locator('#single-viewer [data-viewer-action="zoom-in"]').click();
  await expect(page.locator('#single-viewer [data-viewer-zoom]')).toHaveText('135%');
  await page.locator('#single-viewer [data-viewer-action="reset"]').click();
  await expect(page.locator('#single-viewer [data-viewer-zoom]')).toHaveText('100%');

  await page.locator('.nav-tab[data-tab="double"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'double');
  await waitViewer(page, '#double-viewer-0');
  await waitViewer(page, '#double-viewer-1');
  await expectNoHorizontalOverflow(page, 'mobile double');
  const pane0 = await page.locator('#page-double [data-pane="0"]').boundingBox();
  const pane1 = await page.locator('#page-double [data-pane="1"]').boundingBox();
  expect(pane0.y + pane0.height).toBeLessThanOrEqual(pane1.y + 1);

  await page.locator('.nav-tab[data-tab="guide"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'guide');
  await expect(page.locator('#guide-heading')).toBeVisible();
  await expectNoHorizontalOverflow(page, 'mobile guide');
  const cards = await page.locator('.guide-card').evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().toJSON()));
  expect(cards).toHaveLength(3);
  expect(cards[0].top).toBeLessThan(cards[1].top);
  expect(cards[1].top).toBeLessThan(cards[2].top);
  for (const card of cards) {
    expect(card.left).toBeGreaterThanOrEqual(0);
    expect(card.right).toBeLessThanOrEqual(391);
  }
});

test('平板 768×900：首页两列卡片与各页无横向溢出', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 900 });
  await openApp(page);
  await expectNoHorizontalOverflow(page, 'tablet home');
  await pauseMotion(page);
  await page.locator('.star-node[data-star="3"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'double');
  await waitViewer(page, '#double-viewer-0');
  await expectNoHorizontalOverflow(page, 'tablet double');
  await page.locator('.nav-tab[data-tab="guide"]').click();
  await expect(page.locator('#guide-heading')).toBeVisible();
  await expectNoHorizontalOverflow(page, 'tablet guide');
  const cols = await page.locator('.guide-grid').evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(' ').length);
  expect(cols).toBe(3);
});
