import { test, expect } from '@playwright/test';
import { openApp, pauseMotion, goStar, MANIFEST, GROSS_DEMOS, MICRO_DEMOS } from './helpers.mjs';

test('星图首页呈现七个入口、演示图库与医学年表', async ({ page }) => {
  await openApp(page);
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect(page.locator('#topnav')).toBeHidden();
  await expect(page.locator('#workspace')).toBeHidden();
  await expect(page.locator('.star-node')).toHaveCount(7);
  expect(await page.locator('.star-node .star-name').allTextContents()).toEqual([
    '大体标本', '病理切片', '单图浏览', '双图对照', '使用指南', '大体自测', '切片自测'
  ]);
  expect(await page.locator('.star-node .star-hint').allTextContents()).toEqual([
    '导入标本照片', '导入镜下图片', '拖入图片放大查看', '并排查看细节', '从这里开始', '隐藏文件名', '隐藏文件名'
  ]);
  await expect(page.locator('#home-screen [data-sound-toggle]')).toContainText('音效开');
  await expect(page.locator('#motion-toggle')).toContainText('暂停星空');
  await expect(page.locator('#start-btn')).toContainText('开始看图');
  await expect(page.locator('#start-btn')).toContainText('单图浏览');
  await expect(page.locator('#home-status')).toContainText(`${MANIFEST.length} 张`);
  await expect(page.locator('#home-status')).toContainText('仅在本页打开');
  await expect(page.locator('#chron-year')).toHaveText('1543');
  await expect(page.locator('#chron-label')).toContainText('维萨里');
  await expect(page.locator('.disclaimer-line')).toContainText('不能用于临床诊断');
  // Demo albums are populated and independent.
  await expect(page.locator('#page-gross .file-row')).toHaveCount(GROSS_DEMOS.length);
  await expect(page.locator('#page-micro .file-row')).toHaveCount(MICRO_DEMOS.length);
  // The canvas is live: at least one non-transparent pixel and a sensible pixel ratio.
  const canvas = await page.evaluate(() => {
    const c = document.querySelector('#sky');
    const ctx = c.getContext('2d');
    const data = ctx.getImageData(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1).data;
    return { width: c.width, height: c.height, pixel: Array.from(data) };
  });
  expect(canvas.width).toBeGreaterThan(800);
  expect(canvas.pixel[0] + canvas.pixel[1] + canvas.pixel[2]).toBeGreaterThan(15);
});

test('暂停星空与音效开关可用，音效偏好只写入一个本地键', async ({ page }) => {
  await openApp(page);
  const app = page.locator('#app');
  await expect(app).toHaveAttribute('data-motion', 'on');
  await page.locator('#motion-toggle').click();
  await expect(app).toHaveAttribute('data-motion', 'off');
  await expect(page.locator('#motion-toggle')).toContainText('启动星空');
  await expect(page.locator('#motion-toggle')).toHaveAttribute('aria-pressed', 'false');
  await page.locator('#motion-toggle').click();
  await expect(app).toHaveAttribute('data-motion', 'on');
  await expect(page.locator('#motion-toggle')).toContainText('暂停星空');

  const homeSound = page.locator('#home-screen [data-sound-toggle]');
  await homeSound.click();
  await expect(app).toHaveAttribute('data-sound', 'off');
  await expect(homeSound).toContainText('音效关');
  let storage = await page.evaluate(() => Object.fromEntries(Object.entries(localStorage)));
  expect(storage).toEqual({ 'pathonova-demo:sound': '0' });
  await page.keyboard.press('Control+m');
  await expect(app).toHaveAttribute('data-sound', 'on');
  storage = await page.evaluate(() => Object.fromEntries(Object.entries(localStorage)));
  expect(storage).toEqual({ 'pathonova-demo:sound': '1' });
  await page.reload();
  await page.waitForSelector('#app[data-ready="true"]');
  await expect(page.locator('#app')).toHaveAttribute('data-sound', 'on');
});

test('点击星系播放汇聚转场后进入对应页面，返回星图与开始看图正常', async ({ page }) => {
  await openApp(page);
  const app = page.locator('#app');
  await page.locator('.star-node[data-star="0"]').click();
  // The star map starts its stardust warp before routing.
  await expect(page.locator('#home-screen')).toHaveClass(/is-warping/);
  await expect(app).toHaveAttribute('data-page', 'gross', { timeout: 5000 });
  await expect(page.locator('#home-screen')).toBeHidden();
  await expect(page.locator('#topnav')).toBeVisible();
  await expect(page.locator('#page-gross')).toBeVisible();
  await expect(page.locator('.nav-tab[data-tab="gross"]')).toHaveClass(/is-active/);
  await expect(page).toHaveTitle(/大体标本/);
  await page.locator('.nav-home').click();
  await expect(app).toHaveAttribute('data-page', 'home');
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect(page.locator('#topnav')).toBeHidden();
  await page.locator('#start-btn').click();
  await expect(app).toHaveAttribute('data-page', 'single', { timeout: 5000 });
  await expect(page.locator('#page-single')).toBeVisible();
  await expect(page.locator('.nav-tab[data-tab="single"]')).toHaveClass(/is-active/);
});

test('七个入口路由完整：大体/切片/单图/双图/指南与两类自测', async ({ page }) => {
  await openApp(page);
  const app = page.locator('#app');
  const expected = [
    { index: 0, page: 'gross' },
    { index: 1, page: 'micro' },
    { index: 2, page: 'single' },
    { index: 3, page: 'double' },
    { index: 4, page: 'guide' },
    { index: 5, page: 'gross', quiz: true },
    { index: 6, page: 'micro', quiz: true }
  ];
  for (const entry of expected) {
    await pauseMotion(page);
    await goStar(page, entry.index);
    await expect(app).toHaveAttribute('data-page', entry.page);
    await expect(page.locator(`#page-${entry.page}`)).toBeVisible();
    if (entry.quiz) {
      const kind = entry.page;
      await expect(page.locator(`#page-${kind} [data-testing-banner]`)).toBeVisible();
      await expect(page.locator(`#page-${kind} [data-reveal]`)).toHaveText('显示文件名');
      await expect(page.locator(`#page-${kind} [data-title]`)).toHaveText('想好答案后，查看文件名');
      await expect(page.locator(`#page-${kind} .side-actions [data-action="reset-filter"]`)).toHaveText('结束自测');
    }
    await page.locator('.nav-home').click();
    await expect(app).toHaveAttribute('data-page', 'home');
    await expect(page.locator('#home-screen')).toBeVisible();
  }
});

test('刷新深链可直达双图页与切片自测，Alt+Home 返回星图', async ({ page }) => {
  await openApp(page, '#/double');
  await expect(page.locator('#page-double')).toBeVisible();
  await expect(page.locator('.nav-tab[data-tab="double"]')).toHaveClass(/is-active/);
  await page.keyboard.press('Alt+Home');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');

  await openApp(page, '#/quiz/micro');
  await expect(page.locator('#page-micro')).toBeVisible();
  await expect(page.locator('#page-micro [data-testing-banner]')).toBeVisible();
  await expect(page.locator('#page-micro [data-title]')).toHaveText('想好答案后，查看文件名');
  await page.keyboard.press('Escape');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
});

test('无效 hash 会回到星图且不报错', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/#/not-a-real-page');
  await page.waitForSelector('#app[data-ready="true"]');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect.poll(() => page.evaluate(() => location.hash)).toBe('#/');
  expect(errors).toEqual([]);
});
