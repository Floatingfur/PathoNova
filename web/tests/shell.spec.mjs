import { test, expect } from '@playwright/test';
import {
  openApp, pauseMotion, goStar, waitViewer, ATLAS, BOOK, GROSS_ROWS, MICRO_ROWS, STAR_PAGES
} from './helpers.mjs';

test('研究版星图首页：七个入口、动态图谱计数、原版文案与控件', async ({ page }) => {
  await openApp(page);
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect(page.locator('#topnav')).toBeHidden();
  await expect(page.locator('#workspace')).toBeHidden();
  await expect(page.locator('.star-node')).toHaveCount(7);
  expect(await page.locator('.star-node .star-name').allTextContents()).toEqual([
    '大体标本', '病理切片', '图像识别', '批量识别', '数据与评测', '大体自测', '切片自测'
  ]);
  expect(await page.locator('.star-node .star-hint').allTextContents()).toEqual([
    `${new Set(GROSS_ROWS.map((r) => r.id)).size} 个病变   ·   ${GROSS_ROWS.length} 张图`,
    `${new Set(MICRO_ROWS.map((r) => r.id)).size} 个病变   ·   ${MICRO_ROWS.length} 张图`,
    '照片与数字全片',
    '文件夹与多图',
    '来源与结果',
    '随机抽题',
    '随机抽题'
  ]);
  await expect(page.locator('.brand-kicker')).toHaveText('星辰 · 病理读片室');
  await expect(page.locator('.wordmark')).toHaveText('PathoNova');
  await expect(page.locator('.tagline')).toHaveText('于微观之中，见万千星辰。');
  await expect(page.locator('#home-screen [data-sound-toggle]')).toContainText('音效开');
  await expect(page.locator('#motion-toggle')).toContainText('暂停星空');
  await expect(page.locator('#resume-btn')).toContainText('开始复习');
  await expect(page.locator('#resume-target')).toHaveText('大体标本');
  await expect(page.locator('#home-visited')).toHaveText(`已浏览 0 / ${ATLAS.length} 张`);
  await expect(page.locator('.disclaimer-line')).toHaveText('仅供课程复习，不能用于临床诊断');
  await expect(page.locator('#chron-year')).toHaveText('1543');
  await expect(page.locator('#chron-label')).toContainText('维萨里');
  // Old free-edition-only entries must be gone from the research-edition shell.
  await expect(page.locator('.star-node .star-name', { hasText: '单图浏览' })).toHaveCount(0);
  await expect(page.locator('.star-node .star-name', { hasText: '双图对照' })).toHaveCount(0);
  await expect(page.locator('.star-node .star-name', { hasText: '使用指南' })).toHaveCount(0);
  // Canvas is live.
  const canvas = await page.evaluate(() => {
    const c = document.querySelector('#sky');
    const data = c.getContext('2d').getImageData(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1).data;
    return { width: c.width, pixel: Array.from(data) };
  });
  expect(canvas.width).toBeGreaterThan(800);
  expect(canvas.pixel[0] + canvas.pixel[1] + canvas.pixel[2]).toBeGreaterThan(15);
});

test('暂停星空与音效开关可用；音频文件为公开原版的 11 段', async ({ page }) => {
  await openApp(page);
  const app = page.locator('#app');
  await expect(app).toHaveAttribute('data-motion', 'on');
  await page.locator('#motion-toggle').click();
  await expect(app).toHaveAttribute('data-motion', 'off');
  await expect(page.locator('#motion-toggle')).toContainText('启动星空');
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
  const audio = await page.evaluate(() => Array.from(document.querySelectorAll('audio')).length);
  expect(audio).toBe(0); // audio objects are off-DOM; verify real files by fetching each same-origin cue
  for (const name of ['home', 'open', 'tap', 'tab', 'star0', 'star1', 'star2', 'star3', 'star4', 'star5', 'star6']) {
    const info = await page.evaluate(async (file) => {
      const res = await fetch(`./assets/sounds/${file}.wav`);
      return { ok: res.ok, type: res.headers.get('content-type'), bytes: (await res.arrayBuffer()).byteLength };
    }, name);
    expect(info.ok).toBe(true);
    expect(info.type).toContain('audio/wav');
    expect(info.bytes).toBeGreaterThan(50000);
  }
});

test('点击星系经星尘转场进入页面；返回星图后显示已浏览与继续复习', async ({ page }) => {
  await openApp(page);
  const app = page.locator('#app');
  await page.locator('.star-node[data-star="0"]').click();
  await expect(page.locator('#home-screen')).toHaveClass(/is-warping/);
  await expect(app).toHaveAttribute('data-page', 'gross', { timeout: 6000 });
  await expect(page.locator('#home-screen')).toBeHidden();
  await expect(page.locator('#topnav')).toBeVisible();
  await expect(page.locator('#page-gross')).toBeVisible();
  await expect(page.locator('.nav-tab[data-tab="gross"]')).toHaveClass(/is-active/);
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(page.locator('#page-foot')).toContainText('图谱与识别均在本机运行');
  await page.locator('.nav-home').click();
  await expect(app).toHaveAttribute('data-page', 'home');
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect(page.locator('#topnav')).toBeHidden();
  const visited = await page.evaluate(() => window.__pathonova.history);
  expect(visited.length).toBeGreaterThanOrEqual(1);
  await expect(page.locator('#home-visited')).toHaveText(`已浏览 ${visited.length} / ${ATLAS.length} 张`);
  await expect(page.locator('#resume-label')).toHaveText('继续复习');
  const lastRow = ATLAS.find((r) => r.i === visited[visited.length - 1]);
  await expect(page.locator('#resume-target')).toContainText(lastRow.kind === 'gross' ? '大体 /' : '切片 /');
  await expect(page.locator('#resume-target')).toContainText(BOOK[lastRow.id].name);
});

test('原版五个导航页 + 星图七入口路由；返回星图与键盘快捷键可用', async ({ page }) => {
  await openApp(page);
  const app = page.locator('#app');
  // Seven star entries using paused navigation for deterministic speed.
  for (let index = 0; index < 7; index += 1) {
    await pauseMotion(page);
    await goStar(page, index);
    const pageName = STAR_PAGES[index];
    await expect(page.locator(`#page-${pageName}`)).toBeVisible();
    if (pageName === 'gross' || pageName === 'micro') {
      await expect(page.locator('.nav-tab.is-active')).toHaveAttribute('data-tab', pageName);
      if (index >= 5) {
        await expect(page.locator(`#page-${pageName} [data-reveal]`)).toHaveText('查看答案');
        await expect(page.locator(`#page-${pageName} [data-title]`)).toHaveText('请判断病变并默写依据');
        await expect(page.locator(`#page-${pageName} .atlas-side`)).toBeHidden();
      }
    } else if (pageName === 'recognize') {
      await expect(page.locator('#recognize-heading')).toHaveText('图像识别');
      await expect(page.locator('.nav-tab.is-active')).toHaveAttribute('data-tab', 'recognize');
    } else if (pageName === 'batch') {
      await expect(page.locator('#batch-heading')).toHaveText('批量识别');
      await expect(page.locator('.nav-tab.is-active')).toHaveAttribute('data-tab', 'batch');
    } else if (pageName === 'report') {
      await expect(page.locator('#report-body h2')).toHaveText('本地数据与评测');
      await expect(page.locator('.nav-tab.is-active')).toHaveAttribute('data-tab', 'report');
    }
    await page.locator('.nav-home').click();
    await expect(app).toHaveAttribute('data-page', 'home');
    await expect(page.locator('#home-screen')).toBeVisible();
  }
  // Deep-link and shortcuts.
  await openApp(page, '#/report');
  await expect(page.locator('#report-body h2')).toHaveText('本地数据与评测');
  await page.keyboard.press('Control+m');
  await expect(app).toHaveAttribute('data-sound', 'off');
  await page.keyboard.press('Alt+Home');
  await expect(app).toHaveAttribute('data-page', 'home');
  await openApp(page, '#/quiz/micro');
  await expect(page.locator('#page-micro [data-reveal]')).toHaveText('查看答案');
  await expect(page.locator('#page-micro [data-title]')).toHaveText('请判断病变并默写依据');
  await page.keyboard.press('Escape');
  await expect(app).toHaveAttribute('data-page', 'home');
});

test('无效 hash 回星图；不存在免费版的单图/双图/指南路由', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('/#/not-real');
  await page.waitForSelector('#app[data-ready="true"]');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await expect.poll(() => page.evaluate(() => location.hash)).toBe('#/');
  await page.goto('/#/single');
  await page.waitForSelector('#app[data-ready="true"]');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await expect.poll(() => page.evaluate(() => location.hash)).toBe('#/');
  expect(errors).toEqual([]);
});
