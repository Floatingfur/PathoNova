import { test, expect } from '@playwright/test';
import {
  openApp, waitViewer, fixture, GROSS_DEMOS, MICRO_DEMOS, DISPLAY, readZoom, viewerTransform, dropLocalFiles
} from './helpers.mjs';

test('单图浏览：初始示例、滚轮/按钮/键盘缩放、拖动平移、双击与复位', async ({ page }) => {
  await openApp(page, '#/single');
  const viewer = page.locator('#single-viewer');
  await waitViewer(page, '#single-viewer');
  const expectedDemo = DISPLAY(MICRO_DEMOS[0] || GROSS_DEMOS[0]);
  await expect(page.locator('#single-title')).toHaveText(expectedDemo);
  await expect(page.locator('#single-title')).toHaveAttribute('title', expectedDemo);
  await expect(page.locator('#page-single .viewer-meta')).toContainText('×');
  await expect(viewer.locator('.viewer-toolbar')).toBeVisible();
  await expect(page.locator('#page-single [data-single-action="reset"]')).toBeEnabled();
  await expect(page.locator('#page-single [data-single-action="clear"]')).toBeEnabled();
  await expect(page.locator('#single-title')).toHaveAttribute('title', expectedDemo);
  await expect(page.locator('.status-tag')).toContainText('只在本机打开');
  await expect(page.locator('.foot-local')).toContainText('只在本机打开');

  // Zoom with the toolbar button.
  await viewer.locator('[data-viewer-action="zoom-in"]').click();
  await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('135%');
  await expect(viewer).toHaveClass(/is-zoomed/);
  expect(await viewerTransform(viewer)).toContain('scale(1.35)');
  await expect(viewer.locator('[data-viewer-action="zoom-out"]')).toBeEnabled();
  await expect(viewer.locator('[data-viewer-action="reset"]')).toBeEnabled();

  // Drag pans the zoomed image. A vertical drag is always effective at >100%.
  const viewport = viewer.locator('.viewer-viewport');
  const box = await viewport.boundingBox();
  const beforeDrag = await viewerTransform(viewer);
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 36, box.y + box.height / 2 - 64, { steps: 5 });
  await page.mouse.up();
  const afterDrag = await viewerTransform(viewer);
  expect(afterDrag).not.toBe(beforeDrag);
  expect(afterDrag).toContain('scale(1.35)');

  // Wheel zoom anchors under the pointer and can zoom back out to fit.
  await page.mouse.move(box.x + box.width * .55, box.y + box.height * .55);
  await page.mouse.wheel(0, -320);
  await expect.poll(async () => parseInt(await readZoom(viewer), 10)).toBeGreaterThan(135);
  await page.mouse.wheel(0, 1000);
  await page.mouse.wheel(0, 1000);
  await expect.poll(async () => parseInt(await readZoom(viewer), 10)).toBeLessThanOrEqual(120);
  // Double click resets to complete view.
  await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2);
  await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('100%');
  expect(await viewerTransform(viewer)).toMatch(/translate\(0(?:\.00)?px, 0(?:\.00)?px\) scale\(1\)/);
  await expect(viewer).not.toHaveClass(/is-zoomed/);
  await expect(viewer.locator('[data-viewer-action="zoom-out"]')).toBeDisabled();
  await expect(viewer.locator('[data-viewer-action="reset"]')).toBeDisabled();

  // Keyboard zoom on the focused viewport; 0 resets.
  await viewport.focus();
  await page.keyboard.press('=');
  await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('135%');
  await page.keyboard.press('0');
  await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('100%');
  await viewer.locator('[data-viewer-action="zoom-in"]').click();
  await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('135%');
  await page.locator('#page-single [data-single-action="reset"]').click();
  await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('100%');

  // Clear returns to the empty state without touching the shipped demo image.
  await page.locator('#page-single [data-single-action="clear"]').click();
  await expect(viewer).toHaveAttribute('data-state', 'empty');
  await expect(page.locator('#single-title')).toHaveText('选择本地图片开始浏览');
  await expect(page.locator('#single-viewer .viewer-empty')).toBeVisible();
  await expect(page.locator('#page-single [data-single-action="reset"]')).toBeDisabled();
  await expect(page.locator('#page-single [data-single-action="clear"]')).toBeDisabled();
  await expect(page.locator('#single-viewer .viewer-toolbar')).toBeHidden();
  await expect(page.locator('.page-foot')).toContainText('只在本机打开');
});

test('单图空画布可点击选图；清空后“使用示例图”恢复', async ({ page }) => {
  await openApp(page, '#/single');
  await waitViewer(page, '#single-viewer');
  await page.locator('#page-single [data-single-action="clear"]').click();
  await expect(page.locator('#single-viewer')).toHaveAttribute('data-state', 'empty');

  // Clicking blank canvas opens the native picker; choose a WebP file.
  const [chooser] = await Promise.all([
    page.waitForEvent('filechooser'),
    page.locator('#single-viewer .viewer-viewport').click({ position: { x: 45, y: 140 } })
  ]);
  await chooser.setFiles(fixture('紫粉_合成色卡.webp'));
  await waitViewer(page, '#single-viewer');
  await expect(page.locator('#single-title')).toHaveText('紫粉_合成色卡.webp');
  await expect(page.locator('#page-single .viewer-meta')).toContainText('900 × 600');
  await expect(page.locator('#single-viewer .viewer-img')).toHaveAttribute('src', /^blob:/);

  // Replace via the header button (native picker), then clear and restore the demo.
  const [chooser2] = await Promise.all([
    page.waitForEvent('filechooser'),
    page.locator('.single-panel .panel-actions [data-single-action="pick"]').click()
  ]);
  await chooser2.setFiles(fixture('暖橙_合成色卡.png'));
  await waitViewer(page, '#single-viewer');
  await expect(page.locator('#single-title')).toHaveText('暖橙_合成色卡.png');
  await expect(page.locator('#page-single .viewer-meta')).toContainText('640 × 420');
  await page.locator('#page-single [data-single-action="clear"]').click();
  await expect(page.locator('#single-viewer')).toHaveAttribute('data-state', 'empty');
  await page.locator('#single-viewer [data-single-action="demo"]').click();
  await waitViewer(page, '#single-viewer');
  await expect(page.locator('#single-title')).toHaveText(DISPLAY(MICRO_DEMOS[0] || GROSS_DEMOS[0]));
});

test('单图支持 JPEG/PNG/BMP/WebP/TIFF，TIFF 多页只显示首页', async ({ page }) => {
  await openApp(page, '#/single');
  const viewer = page.locator('#single-viewer');
  await waitViewer(page, '#single-viewer');
  const cases = [
    ['青蓝_合成色卡.jpg', '600 × 800'],
    ['暖橙_合成色卡.png', '640 × 420'],
    ['金绿_合成色卡.bmp', '640 × 420'],
    ['紫粉_合成色卡.webp', '900 × 600'],
    ['靛紫_合成色卡.tif', '640 × 420'],
    ['多页_合成色卡.tif', '400 × 300']
  ];
  for (const [file, dimensions] of cases) {
    await page.locator('#single-file').setInputFiles(fixture(file));
    await waitViewer(page, '#single-viewer');
    await expect(page.locator('#single-title')).toHaveText(file);
    await expect(page.locator('#page-single .viewer-meta')).toContainText(dimensions);
    await expect(viewer.locator('.viewer-img')).toHaveAttribute('src', /^blob:/);
    // Zooming works for every decoded format, including TIFF.
    await viewer.locator('[data-viewer-action="zoom-in"]').click();
    await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('135%');
    await viewer.locator('[data-viewer-action="reset"]').click();
    await expect(viewer.locator('[data-viewer-zoom]')).toHaveText('100%');
  }
});

test('损坏图片显示本地错误状态，可清空恢复', async ({ page }) => {
  await openApp(page, '#/single');
  await waitViewer(page, '#single-viewer');
  await page.locator('#single-file').setInputFiles(fixture('损坏的图片.jpg'));
  const viewer = page.locator('#single-viewer');
  await expect(viewer).toHaveAttribute('data-state', 'error');
  await expect(viewer.locator('[data-viewer-error]')).toBeVisible();
  await expect(viewer.locator('[data-viewer-error]')).toContainText('图片无法读取');
  await expect(viewer.locator('.viewer-empty')).toBeHidden();
  await expect(viewer.locator('.viewer-toolbar')).toBeHidden();
  await expect(page.locator('#single-title')).toHaveText('损坏的图片.jpg');
  await expect(page.locator('#page-single .viewer-meta')).toContainText('格式暂不支持');
  await expect(page.locator('#page-single [data-single-action="reset"]')).toBeDisabled();
  await expect(page.locator('#page-single [data-single-action="clear"]')).toBeEnabled();
  await page.locator('#page-single [data-single-action="clear"]').click();
  await expect(viewer).toHaveAttribute('data-state', 'empty');
  await expect(viewer.locator('.viewer-error')).toBeHidden();
  await expect(viewer.locator('.viewer-empty')).toBeVisible();
});

test('双图对照：左右独立缩放平移复位，单侧清空不影响另一侧', async ({ page }) => {
  await openApp(page, '#/double');
  const left = page.locator('#double-viewer-0');
  const right = page.locator('#double-viewer-1');
  await waitViewer(page, '#double-viewer-0');
  await waitViewer(page, '#double-viewer-1');
  const leftTitle = page.locator('#double-file-0');
  const rightTitle = page.locator('#double-file-1');
  const initialLeftTitle = await leftTitle.textContent();
  const initialRightTitle = await rightTitle.textContent();
  expect(initialLeftTitle).toBe(DISPLAY(GROSS_DEMOS[0] || MICRO_DEMOS[0]));
  expect(initialRightTitle).toBe(DISPLAY(MICRO_DEMOS[0] || GROSS_DEMOS[1]));
  await expect(page.locator('#page-double [data-pane="0"] .viewer-meta')).toContainText('×');
  await expect(page.locator('#page-double [data-pane="1"] .viewer-meta')).toContainText('×');

  const rightBefore = await viewerTransform(right);
  await left.locator('[data-viewer-action="zoom-in"]').click();
  await expect(left.locator('[data-viewer-zoom]')).toHaveText('135%');
  await expect(right.locator('[data-viewer-zoom]')).toHaveText('100%');
  expect(await viewerTransform(right)).toBe(rightBefore);

  const box = await left.locator('.viewer-viewport').boundingBox();
  const leftBeforeDrag = await viewerTransform(left);
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 - 32, box.y + box.height / 2 - 58, { steps: 4 });
  await page.mouse.up();
  expect(await viewerTransform(left)).not.toBe(leftBeforeDrag);
  expect(await viewerTransform(right)).toBe(rightBefore);
  await expect(page.locator('#page-double [data-double-action="reset"][data-side="0"]')).toBeEnabled();
  await expect(page.locator('#page-double [data-double-action="reset"][data-side="1"]')).toBeEnabled();

  // Header reset for left only.
  await page.locator('#page-double [data-double-action="reset"][data-side="0"]').click();
  await expect(left.locator('[data-viewer-zoom]')).toHaveText('100%');
  await expect(right.locator('[data-viewer-zoom]')).toHaveText('100%');

  // Clear right; left remains intact.
  await page.locator('#page-double [data-pane="1"] .viewer-head [data-double-action="clear"]').click();
  await expect(right).toHaveAttribute('data-state', 'empty');
  await expect(rightTitle).toHaveText('可同时选择两张图片');
  await expect(right.locator('.viewer-empty')).toBeVisible();
  await expect(right.locator('.viewer-empty')).toContainText('点击打开图片，或拖入本栏');
  await expect(page.locator('#page-double [data-pane="1"] .viewer-head [data-double-action="reset"]')).toBeDisabled();
  await expect(page.locator('#page-double [data-pane="1"] .viewer-head [data-double-action="clear"]')).toBeDisabled();
  await expect(left).toHaveAttribute('data-state', 'image');
  await expect(leftTitle).toHaveText(initialLeftTitle);

  // Restore only the right pane with its demo button.
  await page.locator('#page-double [data-pane="1"] [data-double-action="demo"]').click();
  await waitViewer(page, '#double-viewer-1');
  await expect(rightTitle).toHaveText(DISPLAY(MICRO_DEMOS[0] || GROSS_DEMOS[1]));
  await expect(leftTitle).toHaveText(initialLeftTitle);
});

test('双图对照：一次选两张按左后右填满，单张只替换落点；拖入与清空可用', async ({ page }) => {
  await openApp(page, '#/double');
  const left = page.locator('#double-viewer-0');
  const right = page.locator('#double-viewer-1');
  await waitViewer(page, '#double-viewer-0');
  await waitViewer(page, '#double-viewer-1');
  const leftTitle = page.locator('#double-file-0');
  const rightTitle = page.locator('#double-file-1');
  await page.locator('#double-file-input-1').setInputFiles([fixture('暖橙_合成色卡.png'), fixture('青蓝_合成色卡.jpg')]);
  await waitViewer(page, '#double-viewer-0');
  await waitViewer(page, '#double-viewer-1');
  await expect(leftTitle).toHaveText('暖橙_合成色卡.png');
  await expect(rightTitle).toHaveText('青蓝_合成色卡.jpg');
  await expect(page.locator('#page-double [data-pane="0"] .viewer-meta')).toContainText('640 × 420');
  await expect(page.locator('#page-double [data-pane="1"] .viewer-meta')).toContainText('600 × 800');

  // A single chosen in either pane replaces only that pane.
  await page.locator('#double-file-input-0').setInputFiles(fixture('金绿_合成色卡.bmp'));
  await waitViewer(page, '#double-viewer-0');
  await expect(leftTitle).toHaveText('金绿_合成色卡.bmp');
  await expect(rightTitle).toHaveText('青蓝_合成色卡.jpg');
  await expect(page.locator('#page-double [data-pane="0"] .viewer-meta')).toContainText('640 × 420');

  // Dropping one local file onto the right pane replaces only the right pane.
  await dropLocalFiles(page, '#page-double [data-pane="1"] .viewer', [
    { path: fixture('紫粉_合成色卡.webp'), name: '右侧拖入_紫粉.webp', type: 'image/webp' }
  ]);
  await waitViewer(page, '#double-viewer-1');
  await expect(rightTitle).toHaveText('右侧拖入_紫粉.webp');
  await expect(leftTitle).toHaveText('金绿_合成色卡.bmp');

  // Dropping two files fills left then right.
  await dropLocalFiles(page, '#page-double [data-pane="1"] .viewer', [
    { path: fixture('暖橙_合成色卡.png'), name: '拖入左_暖橙.png', type: 'image/png' },
    { path: fixture('青蓝_合成色卡.jpg'), name: '拖入右_青蓝.jpg', type: 'image/jpeg' }
  ]);
  await waitViewer(page, '#double-viewer-0');
  await waitViewer(page, '#double-viewer-1');
  await expect(leftTitle).toHaveText('拖入左_暖橙.png');
  await expect(rightTitle).toHaveText('拖入右_青蓝.jpg');
  await expect(page.locator('#page-double [data-pane="0"] .viewer-img')).toHaveAttribute('src', /^blob:/);
  await expect(page.locator('#page-double [data-pane="1"] .viewer-img')).toHaveAttribute('src', /^blob:/);

  // Clearing one side is independent, then clear both.
  await page.locator('#page-double [data-pane="0"] .viewer-head [data-double-action="clear"]').click();
  await expect(left).toHaveAttribute('data-state', 'empty');
  await expect(right).toHaveAttribute('data-state', 'image');
  await expect(rightTitle).toHaveText('拖入右_青蓝.jpg');
  await page.locator('#page-double [data-pane="1"] .viewer-head [data-double-action="clear"]').click();
  await expect(right).toHaveAttribute('data-state', 'empty');
  await expect(leftTitle).toHaveText('可同时选择两张图片');
  await expect(rightTitle).toHaveText('可同时选择两张图片');
});
