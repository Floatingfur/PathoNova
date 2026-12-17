import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import {
  openApp, goTab, waitViewer, fixture, demoPath, ATLAS, BOOK, GROSS_ROWS, MICRO_ROWS
} from './helpers.mjs';

const RESULT_TIMEOUT = 190_000;
const microBreast = MICRO_ROWS.find((r) => r.file === 'micro_breast_cancer_he.jpg') || MICRO_ROWS[0];
const microNormal = MICRO_ROWS.find((r) => r.id === 'normal') || MICRO_ROWS[1];

async function waitRecognizeDone(page) {
  await expect(page.locator('[data-recognize-caption]')).toContainText('模型候选', { timeout: RESULT_TIMEOUT });
  await expect(page.locator('#candidate-list .candidate-row')).toHaveCount(5);
}

test('图像识别（真实本机切片模型）：识别、候选依据、本地原图匹配、导出与重新识别', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await openApp(page, '#/recognize');
  await expect(page.locator('#recognize-heading')).toHaveText('图像识别');
  await expect(page.locator('#candidate-list .candidate-row')).toHaveCount(0);
  await expect(page.locator('[data-recognize-caption]')).toHaveText('识别候选');
  await expect(page.locator('[data-recognize-warning]')).toHaveText('点选候选可查看相应的教材依据。');
  await expect(page.locator('[data-recognize-action="lookup"]')).toBeDisabled();
  await expect(page.locator('[data-recognize-action="export"]')).toBeDisabled();
  await expect(page.locator('#recognize-viewer')).toHaveAttribute('data-state', 'empty');
  await expect(page.locator('[data-recognize-placeholder]')).toBeVisible();

  await page.locator('#recognize-file').setInputFiles(demoPath(microBreast));
  await waitRecognizeDone(page);
  await expect(page.locator('[data-recognize-caption]')).toHaveText('模型候选  ·  切片');
  await expect(page.locator('[data-recognize-status]')).toContainText('已完成 · 切片');
  await expect(page.locator('[data-recognize-status]')).toContainText('全图与 4 个局部视野');
  await expect(page.locator('[data-recognize-info]')).toContainText(microBreast.file);
  await expect(page.locator('[data-recognize-info]')).toContainText('滚轮缩放');
  await expect(page.locator('#recognize-viewer')).toHaveAttribute('data-state', 'image');
  await expect(page.locator('[data-recognize-action="export"]')).toBeEnabled();
  await expect(page.locator('[data-recognize-action="rerun"]')).toBeEnabled();

  const rows = page.locator('#candidate-list .candidate-row');
  const names = await rows.locator('.cand-name').allTextContents();
  expect(names).toHaveLength(5);
  expect(new Set(names).size).toBe(5);
  for (const name of names) expect(name.trim().length).toBeGreaterThan(0);
  expect(names).toContain('乳腺浸润性癌（非特殊型）'); // public breast cancer image, top-5 should include its class
  await expect(rows.first()).toHaveClass(/is-selected/);
  await expect(rows.first()).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#candidate-list .cand-idx').first()).toHaveText('01');
  expect((await page.locator('[data-recognize-warning]').textContent()).trim().length).toBeGreaterThan(0);
  const firstEvidence = await page.locator('[data-recognize-evidence]').innerText();
  expect(firstEvidence).toMatch(/镜下诊断依据|正常对照|教学要点/);
  expect(firstEvidence).toContain(BOOK[Object.keys(BOOK).find((k) => BOOK[k].name === names[0])]?.chapter || '');

  // Clicking another candidate switches the selected row and its teaching evidence.
  await rows.nth(1).click();
  await expect(rows.nth(1)).toHaveClass(/is-selected/);
  await expect(rows.nth(0)).not.toHaveClass(/is-selected/);
  const secondEvidence = await page.locator('[data-recognize-evidence]').innerText();
  expect(secondEvidence).not.toBe(firstEvidence);
  const lookup = page.locator('[data-recognize-action="lookup"]');
  const secondId = Object.keys(BOOK).find((k) => BOOK[k].name === names[1]);
  const secondInAtlas = ATLAS.some((r) => r.kind === 'micro' && r.id === secondId);
  if (secondInAtlas) await expect(lookup).toBeEnabled();
  else {
    await expect(lookup).toBeDisabled();
    await expect(lookup).toHaveText('此类没有同类型本地例图');
  }
  await rows.first().click();

  // Local exact-image match is independent of model candidates; clicking it opens the atlas.
  const matchButton = page.locator('[data-recognize-match]');
  await expect(matchButton).toBeVisible();
  await expect(matchButton).toContainText('本地原图匹配');
  await expect(matchButton).toContainText(BOOK[microBreast.id].name);
  await matchButton.click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'micro');
  await expect(page.locator('#page-micro [data-title]')).toHaveText(BOOK[microBreast.id].name);
  await waitViewer(page, '#page-micro [data-viewer]');

  // Back to recognition: result stays; export report contains the image and top-5 evidence.
  await page.locator('.nav-tab[data-tab="recognize"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'recognize');
  await expect(page.locator('#candidate-list .candidate-row')).toHaveCount(5);
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('[data-recognize-action="export"]').click()
  ]);
  expect(download.suggestedFilename()).toMatch(/\.html$/);
  const html = readFileSync(await download.path(), 'utf8');
  expect(html).toContain('PathoNova · 病理复习记录 · 切片');
  expect(html).toContain(names[0]);
  expect(html).toContain('data:image/jpeg;base64,');
  expect(html).toContain('不能用于临床诊断');

  // Viewer zoom/reset inside recognition.
  const viewer = page.locator('#recognize-viewer');
  const box = await viewer.locator('.viewer-viewport').boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.wheel(0, -360);
  await expect.poll(async () => viewer.locator('.viewer-img').evaluate((img) => img.style.transform)).not.toContain('scale(1)');
  await page.locator('[data-recognize-action="reset"]').click();
  await expect.poll(async () => viewer.locator('.viewer-img').evaluate((img) => img.style.transform)).toMatch(/scale\(1\)/);

  // Explicit slice mode rerun.
  await page.locator('[data-recognize-mode]').selectOption('micro');
  await expect(page.locator('[data-recognize-site]')).toBeHidden();
  await page.locator('[data-recognize-action="rerun"]').click();
  await waitRecognizeDone(page);
  await expect(page.locator('[data-recognize-caption]')).toHaveText('模型候选  ·  切片');
  expect(await page.locator('#candidate-list .cand-name').allTextContents()).toEqual(names);

  // The research UI's gross mode and site selector exist, but the >1.5GB gross branch is not
  // shipped in the browser demo: the page says so instead of fabricating candidates.
  await page.locator('[data-recognize-mode]').selectOption('gross');
  await expect(page.locator('[data-recognize-site]')).toBeVisible();
  await expect(page.locator('[data-recognize-site] option')).not.toHaveCount(0);
  await page.locator('[data-recognize-action="rerun"]').click();
  await expect(page.locator('[data-recognize-caption]')).toHaveText('未能识别', { timeout: 60_000 });
  await expect(page.locator('[data-recognize-status]')).toContainText('未加载大体识别模型');
  await expect(page.locator('#candidate-list .candidate-row')).toHaveCount(0);
  await expect(page.locator('[data-recognize-action="export"]')).toBeDisabled();
  await expect(page.locator('#recognize-viewer')).toHaveAttribute('data-state', 'image');
  await page.locator('[data-recognize-mode]').selectOption('micro');
  await expect(page.locator('[data-recognize-site]')).toBeHidden();

  // Corrupt input gives a clean in-page error; nothing is uploaded.
  await page.locator('#recognize-file').setInputFiles(fixture('损坏的图片.jpg'));
  await expect(page.locator('[data-recognize-caption]')).toHaveText('未能识别', { timeout: 20_000 });
  await expect(page.locator('[data-recognize-status]')).not.toHaveText('');
  await expect(page.locator('#candidate-list .candidate-row')).toHaveCount(0);
  await expect(page.locator('#recognize-viewer')).toHaveAttribute('data-state', 'empty');
  await expect(page.locator('[data-recognize-action="export"]')).toBeDisabled();
  expect(errors).toEqual([]);
});

test('Ctrl+V 粘贴本机切片并在本机识别；真实映射与证据切换', async ({ page }) => {
  await openApp(page, '#/recognize');
  const bytes = Array.from(readFileSync(fixture('剪贴板_本机切片.jpg')));
  await page.evaluate((data) => {
    const file = new File([new Uint8Array(data)], '剪贴板_本机切片.jpg', { type: 'image/jpeg' });
    const dt = new DataTransfer();
    dt.items.add(file);
    document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true }));
  }, bytes);
  await waitRecognizeDone(page);
  await expect(page.locator('[data-recognize-info]')).toContainText('剪贴板_本机切片.jpg');
  await expect(page.locator('[data-recognize-match]')).toBeVisible();
  await expect(page.locator('[data-recognize-match]')).toContainText('本地原图匹配');
  const names = await page.locator('#candidate-list .cand-name').allTextContents();
  expect(names).toHaveLength(5);
  // Local exact copy of the public cholestasis image should hit the local atlas entry.
  await expect(page.locator('[data-recognize-match]')).toContainText(BOOK.liver_cholestasis.name);
  await expect(page.locator('[data-recognize-evidence]')).not.toBeEmpty();
});

test('TIFF 本机切片：先由 UTIF 在内存中解码，再交给切片模型真实识别', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await openApp(page, '#/recognize');
  await page.locator('#recognize-file').setInputFiles(fixture('本机脂肪瘤_验证.tif'));
  await waitRecognizeDone(page);
  await expect(page.locator('[data-recognize-caption]')).toHaveText('模型候选  ·  切片');
  await expect(page.locator('[data-recognize-info]')).toContainText('本机脂肪瘤_验证.tif');
  await expect(page.locator('#recognize-viewer')).toHaveAttribute('data-state', 'image');
  const names = await page.locator('#candidate-list .cand-name').allTextContents();
  expect(names).toHaveLength(5);
  await expect(page.locator('[data-recognize-evidence]')).not.toBeEmpty();
  expect(errors).toEqual([]);
});

test('批量识别：多图本机识别、表格字段、双击查看详情、CSV 导出与清空', async ({ page }) => {
  const files = [microBreast, microNormal];
  await openApp(page, '#/batch');
  await expect(page.locator('#batch-heading')).toHaveText('批量识别');
  await expect(page.locator('[data-batch-status]')).toContainText('添加后在本机逐一识别');
  await expect(page.locator('[data-batch-action="clear"]')).toBeDisabled();
  await expect(page.locator('[data-batch-action="export"]')).toBeDisabled();
  await page.locator('#batch-files').setInputFiles(files.map(demoPath));
  await expect(page.locator('[data-batch-body] tr')).toHaveCount(2);
  await expect(page.locator('[data-batch-status]')).toHaveText('完成 2 张，失败或停止 0 张。', { timeout: RESULT_TIMEOUT });
  await expect(page.locator('[data-batch-action="export"]')).toBeEnabled();
  await expect(page.locator('[data-batch-action="clear"]')).toBeEnabled();
  const firstRow = page.locator('[data-batch-body] tr').nth(0);
  const secondRow = page.locator('[data-batch-body] tr').nth(1);
  const firstCells = await firstRow.locator('td').allTextContents();
  expect(firstCells).toHaveLength(7);
  expect(firstCells[0]).toBe('1');
  expect(firstCells[1]).toBe(files[0].file);
  expect(firstCells[2]).toBe('切片');
  expect(firstCells[3]).toContain(BOOK[files[0].id].name);
  expect(firstCells[4].length).toBeGreaterThan(0);
  expect(firstCells[5]).toContain('、');
  expect(firstCells[6].length).toBeGreaterThan(0);
  const secondCells = await secondRow.locator('td').allTextContents();
  expect(secondCells[0]).toBe('2');
  expect(secondCells[1]).toBe(files[1].file);
  expect(secondCells[2]).toBe('切片');
  expect(secondCells[3]).toContain(BOOK[files[1].id].name);

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('[data-batch-action="export"]').click()
  ]);
  expect(download.suggestedFilename()).toMatch(/\.csv$/);
  const csvBuffer = readFileSync(await download.path());
  expect(csvBuffer[0]).toBe(0xEF);
  expect(csvBuffer[1]).toBe(0xBB);
  expect(csvBuffer[2]).toBe(0xBF);
  const csv = csvBuffer.toString('utf8').replace(/^\uFEFF/, '');
  const lines = csv.split(/\r?\n/).filter(Boolean);
  expect(lines[0]).toBe('文件,类型,课程原图匹配,模型候选1,模型候选2,模型候选3,复核提示');
  expect(lines).toHaveLength(3);
  expect(lines[1]).toContain(files[0].file);
  expect(lines[2]).toContain(files[1].file);
  expect(lines[1]).toContain('切片');

  // Double-click row 1 opens detail in 图像识别 with file and mode.
  await firstRow.dblclick();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'recognize');
  await waitRecognizeDone(page);
  await expect(page.locator('[data-recognize-info]')).toContainText(files[0].file);
  await expect(page.locator('[data-recognize-mode]')).toHaveValue('auto');

  // Return to batch, clear.
  await goTab(page, 'batch');
  await expect(page.locator('[data-batch-body] tr')).toHaveCount(2);
  await page.locator('[data-batch-action="clear"]').click();
  await expect(page.locator('[data-batch-body] tr')).toHaveCount(0);
  await expect(page.locator('[data-batch-status]')).toHaveText('添加图片后自动开始识别。');
  await expect(page.locator('[data-batch-action="export"]')).toBeDisabled();
});
