import { test, expect } from '@playwright/test';
import { existsSync, statSync } from 'node:fs';
import {
  openApp, goStar, waitViewer, album, activeRowId, fixture,
  dropLocalFiles, GROSS_DEMOS, MICRO_DEMOS, DISPLAY, MANIFEST
} from './helpers.mjs';

const nameOfDemoId = (id) => {
  const entry = MANIFEST.find((item) => `demo:${item.file}` === id);
  return entry ? DISPLAY(entry) : null;
};

test('双相册初始载入公开示例图，元信息与图片状态正确', async ({ page }) => {
  await openApp(page, '#/gross');
  const gross = album(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length);
  await expect(gross.locator('[data-count]')).toHaveText(`${GROSS_DEMOS.length} 张`);
  await expect(gross.locator('[data-title]')).toHaveText(DISPLAY(GROSS_DEMOS[0]));
  await expect(gross.locator('[data-position]')).toHaveText(`浏览 · 1 / ${GROSS_DEMOS.length}`);
  await expect(gross.locator('.viewer-meta')).toContainText('×');
  await expect(gross.locator('.viewer-meta')).toContainText('滚轮缩放');
  await expect(gross.locator('.viewer-toolbar')).toBeVisible();
  // The other album has its own items and state.
  const micro = album(page, 'micro');
  await expect(micro.locator('.file-row')).toHaveCount(MICRO_DEMOS.length);
  expect(await micro.locator('.file-row').allTextContents()).not.toEqual(await gross.locator('.file-row').allTextContents());
  // Search in gross does not alter micro's count.
  await gross.locator('[data-search]').fill(DISPLAY(GROSS_DEMOS[1]));
  await expect(micro.locator('[data-count]')).toHaveText(`${MICRO_DEMOS.length} 张`);
});

test('相册按文件名筛选、无结果提示、清除与恢复', async ({ page }) => {
  await openApp(page, '#/gross');
  const gross = album(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  const search = gross.locator('[data-search]');
  const targetName = DISPLAY(GROSS_DEMOS[1]);
  const expectedMatches = GROSS_DEMOS.filter((entry) => DISPLAY(entry).toLowerCase().includes(targetName.toLowerCase())).length;
  await search.fill(targetName);
  await expect(gross.locator('.file-row')).toHaveCount(expectedMatches);
  await expect(gross.locator('[data-count]')).toHaveText(`${expectedMatches} / ${GROSS_DEMOS.length} 张`);
  await expect(gross.locator('[data-title]')).toHaveText(targetName);
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(gross.locator('[data-search-clear]')).toBeVisible();

  await search.fill('完全不存在的病名XYZ');
  await expect(gross.locator('.file-row')).toHaveCount(0);
  await expect(gross.locator('[data-count]')).toHaveText(`0 / ${GROSS_DEMOS.length} 张`);
  await expect(gross.locator('[data-title]')).toHaveText('没有符合条件的图片');
  await expect(gross.locator('[data-viewer]')).toHaveAttribute('data-state', 'empty');
  await expect(gross.locator('[data-viewer-empty]')).toBeVisible();
  await expect(gross.locator('[data-empty-message]')).toHaveText('未找到匹配图片');
  await expect(gross.locator('[data-empty-reset]')).toBeVisible();
  await expect(gross.locator('[data-empty-pick]')).toBeHidden();
  await gross.locator('[data-empty-reset]').click();
  await expect(search).toHaveValue('');
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length);
  await expect(gross.locator('[data-count]')).toHaveText(`${GROSS_DEMOS.length} 张`);
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(gross.locator('[data-title]')).toHaveText(DISPLAY(GROSS_DEMOS[0]));

  // The inline clear icon works and keeps focus in the search field.
  await search.fill(targetName);
  await gross.locator('[data-search-clear]').click();
  await expect(search).toHaveValue('');
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length);
  await expect(search).toBeFocused();
});

test('自测状态机：遮住、揭晓、切图再隐藏、列表匿名、结束恢复', async ({ page }) => {
  await openApp(page, '#/gross');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'gross');
  const gross = album(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  const reveal = gross.locator('[data-reveal]');
  const reset = gross.locator('.side-actions [data-action="reset-filter"]');
  const search = gross.locator('[data-search]');
  const title = gross.locator('[data-title]');

  // Enter self-test from the normal browse state.
  await reveal.click();
  await expect(gross.locator('[data-testing-banner]')).toBeVisible();
  await expect(gross.locator('[data-search-box]')).toBeHidden();
  await expect(reset).toHaveText('结束自测');
  await expect(reveal).toHaveText('显示文件名');
  await expect(title).toHaveText('想好答案后，查看文件名');
  await expect(gross.locator('.file-name')).toHaveText(GROSS_DEMOS.map((_, i) => `图片 ${String(i + 1).padStart(3, '0')}`));
  await expect(gross.locator('.file-order')).toHaveText(GROSS_DEMOS.map((_, i) => String(i + 1).padStart(3, '0')));
  await expect(gross.locator('[data-position]')).toHaveText(`自测 · 1 / ${GROSS_DEMOS.length}`);
  // The filename must not leak through visible text, alt text or tooltips.
  for (const entry of GROSS_DEMOS) {
    expect(await gross.innerText()).not.toContain(DISPLAY(entry));
  }
  const visibleNames = await gross.locator('.file-row').evaluateAll((rows) => rows.map((row) => row.getAttribute('title') || ''));
  expect(visibleNames.every((value) => value === '')).toBe(true);
  await expect(gross.locator('.viewer-img')).toHaveAttribute('alt', '自测图片，文件名已隐藏');

  const firstId = await activeRowId(page, 'gross');
  const firstAnswer = nameOfDemoId(firstId);
  expect(firstAnswer).toBeTruthy();
  // Reveal the current answer only.
  await reveal.click();
  await expect(title).toHaveText(firstAnswer);
  await expect(reveal).toHaveText('遮住文件名');
  await expect(gross.locator('[data-testing-banner]')).toBeVisible();
  await expect(gross.locator('[data-search-box]')).toBeHidden();
  await expect(reset).toHaveText('结束自测');
  await expect(gross.locator('.file-name')).toHaveText(GROSS_DEMOS.map((_, i) => `图片 ${String(i + 1).padStart(3, '0')}`));
  await expect(gross.locator('.viewer-img')).toHaveAttribute('alt', new RegExp(firstAnswer.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));

  // Moving to the next image hides the filename again.
  await gross.locator('[data-action="next"]').click();
  await expect(title).toHaveText('想好答案后，查看文件名');
  await expect(reveal).toHaveText('显示文件名');
  const secondId = await activeRowId(page, 'gross');
  expect(secondId).not.toBe(firstId);
  await expect(gross.locator('.viewer-img')).toHaveAttribute('alt', '自测图片，文件名已隐藏');
  const secondAnswer = nameOfDemoId(secondId);
  await waitViewer(page, '#page-gross [data-viewer]');
  await reveal.click();
  await expect(title).toHaveText(secondAnswer);

  // ArrowRight behaves like 下一张 and re-hides the new image.
  await page.keyboard.press('ArrowRight');
  await expect(title).toHaveText('想好答案后，查看文件名');
  const thirdId = await activeRowId(page, 'gross');
  expect(thirdId).not.toBe(secondId);
  await waitViewer(page, '#page-gross [data-viewer]');
  await page.keyboard.press('ArrowLeft');
  await expect(title).toHaveText('想好答案后，查看文件名');
  expect(await activeRowId(page, 'gross')).toBe(secondId);
  await waitViewer(page, '#page-gross [data-viewer]');

  // Random quiz excludes the current image while in self-test.
  await gross.locator('[data-action="random-quiz"]').click();
  await expect(title).toHaveText('想好答案后，查看文件名');
  expect(await activeRowId(page, 'gross')).not.toBe(secondId);
  await waitViewer(page, '#page-gross [data-viewer]');
  const beforeRepeat = await activeRowId(page, 'gross');
  await gross.locator('[data-action="random-quiz"]').click();
  await expect(title).toHaveText('想好答案后，查看文件名');
  expect(await activeRowId(page, 'gross')).not.toBe(beforeRepeat);
  await waitViewer(page, '#page-gross [data-viewer]');

  // End self-test: real names, search and browse position return; current image stays.
  const stillShowing = await activeRowId(page, 'gross');
  await reset.click();
  await expect(gross.locator('[data-testing-banner]')).toBeHidden();
  await expect(gross.locator('[data-search-box]')).toBeVisible();
  await expect(reset).toHaveText('清空筛选');
  await expect(reveal).toHaveText('遮住文件名');
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length);
  expect(await gross.locator('.file-name').allTextContents()).toEqual(GROSS_DEMOS.map(DISPLAY));
  await expect(title).toHaveText(nameOfDemoId(stillShowing));
  expect(await activeRowId(page, 'gross')).toBe(stillShowing);
  const stillIndex = GROSS_DEMOS.findIndex((entry) => `demo:${entry.file}` === stillShowing);
  await expect(gross.locator('[data-position]')).toHaveText(`浏览 · ${stillIndex + 1} / ${GROSS_DEMOS.length}`);
});

test('切片自测从星图直接抽题，且两相册状态互不影响', async ({ page }) => {
  await openApp(page);
  await goStar(page, 6); // 切片自测
  const micro = album(page, 'micro');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'micro');
  await expect(micro.locator('[data-testing-banner]')).toBeVisible();
  await expect(micro.locator('[data-title]')).toHaveText('想好答案后，查看文件名');
  await expect(micro.locator('[data-reveal]')).toHaveText('显示文件名');
  await expect(micro.locator('[data-search-box]')).toBeHidden();
  await expect(micro.locator('.file-row')).toHaveCount(MICRO_DEMOS.length);
  await waitViewer(page, '#page-micro [data-viewer]');
  await micro.locator('[data-reveal]').click();
  const answer = await micro.locator('[data-title]').textContent();
  expect(MICRO_DEMOS.map(DISPLAY)).toContain(answer);
  // Gross album remains a normal, populated browser.
  const gross = album(page, 'gross');
  await expect(gross.locator('[data-testing-banner]')).toBeHidden();
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length);
});

test('添加本地图片、去重、更新星图状态、清空列表不删原文件、重载示例', async ({ page }) => {
  await openApp(page, '#/gross');
  const gross = album(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  const png = fixture('暖橙_合成色卡.png');
  const jpg = fixture('青蓝_合成色卡.jpg');
  const mtimeBefore = statSync(png).mtimeMs;
  await gross.locator('[data-input-images]').setInputFiles([png, jpg, fixture('说明.txt')]);
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length + 2);
  await expect(gross.locator('[data-count]')).toHaveText(`${GROSS_DEMOS.length + 2} 张`);
  await expect(gross.locator('[data-title]')).toHaveText('暖橙_合成色卡.png');
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(gross.locator('.viewer-meta')).toContainText('640 × 420');
  await expect(page.locator('#toast-region')).toContainText('已添加 2 张图片');
  await expect(page.locator('#toast-region')).toContainText('不会上传');
  await expect(page.locator('#home-status')).toContainText(`已备好 ${MANIFEST.length + 2} 张`);
  await expect(page.locator('#home-status')).toContainText('其中本地 2 张');
  await expect(gross.locator('.file-name').last()).toHaveText('青蓝_合成色卡.jpg');

  // Adding the same files again is a no-op with a clear message.
  await gross.locator('[data-input-images]').setInputFiles([png, jpg]);
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length + 2);
  await expect(page.locator('#toast-region')).toContainText('没有新增图片');
  await expect(page.locator('#toast-region')).toContainText('已在列表中');

  // Local images can be zoomed like demos; meta updates to real dimensions.
  await expect(gross.locator('.viewer-img')).toHaveAttribute('src', /^blob:/);
  await gross.locator('[data-viewer-action="zoom-in"]').click();
  await expect(gross.locator('[data-viewer-zoom]')).toHaveText('135%');
  await gross.locator('[data-viewer-action="reset"]').click();
  await expect(gross.locator('[data-viewer-zoom]')).toHaveText('100%');

  // Clearing the in-memory list never touches the source files on disk.
  await gross.locator('.side-actions [data-action="clear-all"]').click();
  await expect(gross.locator('.file-row')).toHaveCount(0);
  await expect(gross.locator('[data-title]')).toHaveText('选择图片开始浏览');
  await expect(gross.locator('[data-viewer]')).toHaveAttribute('data-state', 'empty');
  await expect(gross.locator('[data-viewer-empty]')).toBeVisible();
  await expect(gross.locator('[data-empty-pick]')).toBeVisible();
  await expect(page.locator('#toast-region')).toContainText('原文件保留在你的设备上');
  expect(existsSync(png)).toBe(true);
  expect(statSync(png).mtimeMs).toBe(mtimeBefore);
  await expect(page.locator('#home-status')).toContainText(`示例图库已备好 · ${MICRO_DEMOS.length} 张`);

  // Reload examples into the emptied album.
  await gross.locator('[data-empty-samples]').click();
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length);
  await expect(page.locator('#toast-region')).toContainText('已载入');
  await waitViewer(page, '#page-gross [data-viewer]');
});

test('选择文件夹会递归导入子目录图片并忽略非图片文件', async ({ page }) => {
  await openApp(page, '#/micro');
  const micro = album(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  await micro.locator('[data-input-folder]').setInputFiles(fixture('folder_upload'));
  await expect(micro.locator('.file-row')).toHaveCount(MICRO_DEMOS.length + 2);
  const names = await micro.locator('.file-name').allTextContents();
  expect(names).toContain('测试_心肌梗死_合成图.png');
  expect(names).toContain('测试_肺炎_合成图.jpg');
  expect(names.join('|')).not.toContain('notes.txt');
  await expect(page.locator('#toast-region')).toContainText('已添加 2 张图片');
  await waitViewer(page, '#page-micro [data-viewer]');
});

test('拖入本地图片到相册后加入并显示；拖到首页只给提示', async ({ page }) => {
  await openApp(page);
  await dropLocalFiles(page, '#home-screen', [
    { path: fixture('暖橙_合成色卡.png'), name: '首页拖入_示意.png', type: 'image/png' }
  ]);
  await expect(page.locator('#toast-region')).toContainText('先打开单图浏览');
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');

  await goStar(page, 0);
  await waitViewer(page, '#page-gross [data-viewer]');
  await dropLocalFiles(page, '#page-gross', [
    { path: fixture('暖橙_合成色卡.png'), name: '拖入_暖橙示意.png', type: 'image/png' }
  ]);
  const gross = album(page, 'gross');
  await expect(gross.locator('.file-row')).toHaveCount(GROSS_DEMOS.length + 1);
  await expect(gross.locator('.file-name').last()).toHaveText('拖入_暖橙示意.png');
  await expect(gross.locator('[data-title]')).toHaveText('拖入_暖橙示意.png');
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(gross.locator('.viewer-img')).toHaveAttribute('src', /^blob:/);
});
