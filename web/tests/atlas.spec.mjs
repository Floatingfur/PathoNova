import { test, expect } from '@playwright/test';
import {
  openApp, goStar, goTab, waitViewer, atlas, transformOf, ATLAS, BOOK,
  GROSS_ROWS, MICRO_ROWS, pairedLesion, unpairedLesion
} from './helpers.mjs';

const NUMERALS = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二', '十三', '十四', '十五', '十六', '十七', '十八', '十九', '二十'];
function chapterOrder(chapter = '') {
  if (chapter.includes('正常组织')) return 98;
  const raw = chapter.split('章')[0].replace(/^第/, '').replace(/^正常组织学/, '');
  const idx = NUMERALS.indexOf(raw);
  return idx >= 0 ? idx : 99;
}
function orderedIds(rows) {
  return Array.from(new Set(rows.map((r) => r.id))).sort((a, b) => chapterOrder(BOOK[a].chapter) - chapterOrder(BOOK[b].chapter));
}
async function selectByName(page, kind, name) {
  const a = atlas(page, kind);
  await a.locator('[data-search]').fill(name);
  const exact = a.locator('[data-lesion-list] button', { hasText: name });
  if (await exact.count()) await exact.first().click();
  await expect(a.locator('[data-title]')).toHaveText(name);
}

test('原版大体/切片目录：默认选中、条目与证据卡、来源和计数', async ({ page }) => {
  await openApp(page, '#/gross');
  const gross = atlas(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  const grossIds = orderedIds(GROSS_ROWS);
  expect(await gross.locator('[data-lesion-list] button').allTextContents()).toEqual(grossIds.map((id) => BOOK[id].name));
  await expect(gross.locator('[data-heading]')).toHaveText('大体目录');
  await expect(gross.locator('[data-count]')).toHaveText(`${grossIds.length} 项 · ${GROSS_ROWS.length} 张`);
  const firstId = grossIds[0];
  await expect(gross.locator('[data-title]')).toHaveText(BOOK[firstId].name);
  await expect(gross.locator('[data-caption]')).toHaveText(BOOK[firstId].chapter);
  await expect(gross.locator('[data-meta]')).toContainText('公开示例');
  await expect(gross.locator('[data-meta]')).toContainText('演示图谱');
  await expect(gross.locator('[data-meta]')).toContainText('滚轮放大，拖动平移');
  await expect(gross.locator('[data-evidence]')).toContainText('大体诊断依据');
  for (const point of BOOK[firstId].gross) await expect(gross.locator('[data-evidence]')).toContainText(point);
  if (BOOK[firstId].gross_pages) {
    await expect(gross.locator('[data-evidence]')).toContainText(`《病理学》第 10 版 · 第 ${BOOK[firstId].gross_pages} 页`);
  }
  await expect(gross.locator('[data-thumbs] .atlas-thumb')).toHaveCount(1);
  await expect(gross.locator('[data-thumbs] .atlas-thumb.is-active')).toHaveCount(1);

  await goTab(page, 'micro');
  const micro = atlas(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  const microIds = orderedIds(MICRO_ROWS);
  expect(await micro.locator('[data-lesion-list] button').allTextContents()).toEqual(microIds.map((id) => BOOK[id].name));
  await expect(micro.locator('[data-heading]')).toHaveText('切片目录');
  await expect(micro.locator('[data-count]')).toHaveText(`${microIds.length} 项 · ${MICRO_ROWS.length} 张`);
  await expect(micro.locator('[data-search]')).toHaveAttribute('placeholder', '搜索病名、别名或镜下特征');
  await expect(micro.locator('[data-evidence]')).toContainText('镜下诊断依据');
});

test('目录搜索（病名/别名）、章节筛选、资料筛选、无结果与清空筛选', async ({ page }) => {
  await openApp(page, '#/gross');
  const gross = atlas(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  const search = gross.locator('[data-search]');

  // Alias search: 心梗 -> 心肌梗死
  await search.fill('心梗');
  await expect(gross.locator('[data-title]')).toHaveText('心肌梗死');
  expect(await gross.locator('[data-lesion-list] button').allTextContents()).toContain('心肌梗死');
  await expect(gross.locator('[data-count]')).toHaveText('1 项 · 1 张');
  await expect(gross.locator('.atlas-clear-filter')).toBeEnabled();
  await gross.locator('.atlas-clear-filter').click();
  await expect(search).toHaveValue('');
  await expect(gross.locator('[data-count]')).toHaveText(`${orderedIds(GROSS_ROWS).length} 项 · ${GROSS_ROWS.length} 张`);

  // Chapter filter.
  const chapterOptions = await gross.locator('[data-chapter] option').allTextContents();
  expect(chapterOptions[0]).toBe('全部教材章节');
  const targetChapter = '第六章 肿瘤';
  expect(chapterOptions).toContain(targetChapter);
  await gross.locator('[data-chapter]').selectOption({ label: targetChapter });
  const names = await gross.locator('[data-lesion-list] button').allTextContents();
  expect(names.length).toBeGreaterThan(0);
  for (const name of names) {
    const entry = Object.values(BOOK).find((c) => c.name === name);
    expect(entry.chapter).toBe(targetChapter);
  }
  await expect(gross.locator('[data-thumbs]')).toBeVisible();
  await gross.locator('.atlas-clear-filter').click();
  await expect(gross.locator('[data-chapter]')).toHaveValue('');

  // Filter dropdown and no results.
  const filterOptions = await gross.locator('[data-filter] option').allTextContents();
  expect(filterOptions).toEqual(expect.arrayContaining(['全部资料', '仅可自测的图片', '公开示例']));
  await gross.locator('[data-filter]').selectOption('source:公开示例');
  await expect(gross.locator('[data-count]')).toContainText(`${GROSS_ROWS.length} 张`);
  await gross.locator('[data-filter]').selectOption('all');
  await search.fill('完全不存在的病名XYZ');
  await expect(gross.locator('[data-lesion-list] button')).toHaveCount(0);
  await expect(gross.locator('.atlas-list-empty')).toHaveText('没有符合条件的大体标本');
  await expect(gross.locator('[data-title]')).toHaveText('没有符合条件的大体标本');
  await expect(gross.locator('[data-reveal]')).toBeDisabled();
  await expect(gross.locator('[data-action="prev"]')).toBeDisabled();
  await expect(gross.locator('[data-action="next"]')).toBeDisabled();
  await expect(gross.locator('[data-pair]')).toBeHidden();
  await expect(gross.locator('[data-evidence]')).toBeEmpty();
  await expect(gross.locator('[data-viewer]')).toHaveAttribute('data-state', 'empty');
  await expect(gross.locator('[data-count]')).toHaveText(`0 项 · 0 张`);
  await gross.locator('.atlas-clear-filter').click();
  await expect(search).toHaveValue('');
  await expect(gross.locator('[data-title]')).toHaveText(BOOK[orderedIds(GROSS_ROWS)[0]].name);
  await waitViewer(page, '#page-gross [data-viewer]');
});

test('自测遮住答案：隐藏目录侧栏/缩略图/配对，显示默写提示；查看答案恢复', async ({ page }) => {
  await openApp(page, '#/micro');
  const micro = atlas(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  const title = micro.locator('[data-title]');
  const name = await title.textContent();
  const id = Object.keys(BOOK).find((key) => BOOK[key].name === name);
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-caption]')).toHaveText('病理切片 · 看图自测');
  await expect(title).toHaveText('请判断病变并默写依据');
  await expect(micro.locator('[data-reveal]')).toHaveText('查看答案');
  await expect(micro.locator('.atlas-side')).toBeHidden();
  await expect(micro.locator('[data-thumbs]')).toBeHidden();
  await expect(micro.locator('[data-pair]')).toBeHidden();
  await expect(micro.locator('[data-position]')).toBeHidden();
  await expect(micro.locator('[data-meta]')).toHaveText('滚轮放大，双击复位');
  await expect(micro.locator('[data-evidence]')).toContainText('先看图，默写依据');
  await expect(micro.locator('[data-evidence]')).toContainText('想好病名后，按形态、分布和结构变化逐点回忆。');
  await expect(micro.locator('.viewer-img')).toHaveAttribute('alt', '自测图片，病名已隐藏');
  expect(await micro.innerText()).not.toContain(name);
  await micro.locator('[data-reveal]').click();
  await expect(title).toHaveText(name);
  await expect(micro.locator('[data-reveal]')).toHaveText('遮住答案');
  await expect(micro.locator('.atlas-side')).toBeVisible();
  await expect(micro.locator('[data-thumbs]')).toBeVisible();
  await expect(micro.locator('[data-pair]')).toBeVisible();
  await expect(micro.locator('[data-caption]')).toHaveText(BOOK[id].chapter);
  await expect(micro.locator('[data-evidence]')).toContainText('镜下诊断依据');
  await expect(micro.locator('.viewer-img')).toHaveAttribute('alt', new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));

  // Random self-test hides again and uses only this album's items.
  await micro.locator('[data-action="random-quiz"]').click();
  await expect(micro.locator('.atlas-side')).toBeHidden();
  await expect(title).toHaveText('请判断病变并默写依据');
  await expect(micro.locator('[data-reveal]')).toHaveText('查看答案');
  const revealed = await page.evaluate(() => document.querySelector('#page-micro [data-viewer]').dataset.state);
  expect(revealed).toBe('image');
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-meta]')).toContainText('演示图谱');
});

test('多图病变的上一张/下一张与随机自测；查看答案后翻图重新隐藏', async ({ page }) => {
  await openApp(page, '#/micro');
  const micro = atlas(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  // A lesion with more than one image in the public demo atlas.
  const counts = new Map();
  for (const row of MICRO_ROWS) counts.set(row.id, (counts.get(row.id) || 0) + 1);
  const multiId = Array.from(counts.entries()).find(([, n]) => n > 1)?.[0];
  expect(multiId).toBeTruthy();
  await selectByName(page, 'micro', BOOK[multiId].name);
  await waitViewer(page, '#page-micro [data-viewer]');
  const firstSrc = await micro.locator('.viewer-img').getAttribute('src');
  await expect(micro.locator('[data-position]')).toHaveText('1 / 2');
  await expect(micro.locator('[data-action="prev"]')).toBeEnabled();
  await expect(micro.locator('[data-action="next"]')).toBeEnabled();
  await expect(micro.locator('[data-thumbs] .atlas-thumb')).toHaveCount(2);
  await micro.locator('[data-action="next"]').click();
  await waitViewer(page, '#page-micro [data-viewer]');
  await expect(micro.locator('[data-position]')).toHaveText('2 / 2');
  const secondSrc = await micro.locator('.viewer-img').getAttribute('src');
  expect(secondSrc).not.toBe(firstSrc);
  // Enter self-test from image 2/2, reveal: next remains revealed; hide again then next -> wrap to 1/2 blind.
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-reveal]')).toHaveText('查看答案');
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-reveal]')).toHaveText('遮住答案');
  await expect(micro.locator('[data-title]')).toHaveText(BOOK[multiId].name);
  await micro.locator('[data-action="next"]').click();
  await expect(micro.locator('[data-title]')).toHaveText(BOOK[multiId].name);
  await expect(micro.locator('[data-position]')).toHaveText('1 / 2');
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-title]')).toHaveText('请判断病变并默写依据');
  await expect(micro.locator('[data-reveal]')).toHaveText('查看答案');
  await micro.locator('[data-action="next"]').click();
  await waitViewer(page, '#page-micro [data-viewer]');
  await micro.locator('[data-reveal]').click();
  await expect(micro.locator('[data-position]')).toHaveText('2 / 2');
  await expect(micro.locator('.viewer-img')).toHaveAttribute('src', secondSrc);
});

test('同病变跨图谱配对：查看对应大体/切片，再返回原图并保留位置', async ({ page }) => {
  const paired = pairedLesion();
  test.skip(!paired, 'demo atlas has no paired lesion');
  const name = BOOK[paired.id].name;
  await openApp(page, '#/gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  // First select a different gross entry to prove paired preview is separate.
  const gross = atlas(page, 'gross');
  const another = BOOK[orderedIds(GROSS_ROWS).find((id) => id !== paired.id)] || null;
  if (another) {
    await selectByName(page, 'gross', another.name);
    await waitViewer(page, '#page-gross [data-viewer]');
  }
  await goTab(page, 'micro');
  const micro = atlas(page, 'micro');
  await waitViewer(page, '#page-micro [data-viewer]');
  await selectByName(page, 'micro', name);
  await waitViewer(page, '#page-micro [data-viewer]');
  await expect(micro.locator('[data-pair]')).toBeEnabled();
  await expect(micro.locator('[data-pair]')).toContainText('查看对应大体标本');
  await expect(micro.locator('[data-pair-hint]')).toHaveText('按同一病变配对，未必来自同一病例。');
  await micro.locator('[data-pair]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'gross');
  await expect(gross.locator('[data-title]')).toHaveText(name);
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(gross.locator('[data-pair]')).toContainText('返回原切片');
  await expect(gross.locator('[data-pair-hint]')).toHaveText('返回刚才浏览的切片，保留筛选和图片位置。');
  await gross.locator('[data-pair]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'micro');
  await expect(micro.locator('[data-title]')).toHaveText(name);
  await expect(micro.locator('[data-pair]')).toContainText('查看对应大体标本');
  await expect(micro.locator('[data-pair-hint]')).toHaveText('按同一病变配对，未必来自同一病例。');
  // Returning to gross now restores the previously saved gross selection.
  if (another) {
    await goTab(page, 'gross');
    await expect(gross.locator('[data-title]')).toHaveText(another.name);
  }
});

test('未收录对应图谱的病历：配对按钮禁用并给出原版提示', async ({ page }) => {
  const row = unpairedLesion('gross') || unpairedLesion('micro');
  test.skip(!row, 'all demo lesions are paired');
  const kind = row.kind;
  await openApp(page, `#/${kind}`);
  const a = atlas(page, kind);
  await waitViewer(page, `#page-${kind} [data-viewer]`);
  await selectByName(page, kind, BOOK[row.id].name);
  await expect(a.locator('[data-pair]')).toBeDisabled();
  await expect(a.locator('[data-pair]')).toContainText(kind === 'gross' ? '查看对应切片' : '查看对应大体标本');
  await expect(a.locator('[data-pair-hint]')).toHaveText(kind === 'gross' ? '本地未收录该病变的切片。' : '本地未收录该病变的大体标本。');
});

test('图谱查看器保留原版缩放、拖动、双击与复位按钮（无额外浮层工具条）', async ({ page }) => {
  await openApp(page, '#/gross');
  const viewer = page.locator('#page-gross [data-viewer]');
  await waitViewer(page, '#page-gross [data-viewer]');
  await expect(viewer.locator('.viewer-toolbar')).toHaveCount(0);
  const box = await viewer.locator('.viewer-viewport').boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.wheel(0, -420);
  await expect.poll(async () => transformOf(viewer)).toMatch(/scale\((?!1\))\d/);
  const zoomed = await transformOf(viewer);
  expect(zoomed).not.toContain('scale(1)');
  const before = zoomed;
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 - 34, box.y + box.height / 2 - 54, { steps: 4 });
  await page.mouse.up();
  await expect.poll(async () => transformOf(viewer)).not.toBe(before);
  await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2);
  await expect.poll(async () => transformOf(viewer)).toMatch(/scale\(1\)/);
  await page.mouse.wheel(0, -420);
  await expect.poll(async () => transformOf(viewer)).not.toContain('scale(1)');
  await page.locator('#page-gross [data-action="viewer-reset"]').click();
  await expect.poll(async () => transformOf(viewer)).toMatch(/scale\(1\)/);
});

test('浏览记录与继续复习：刷新后保留已浏览编号、首页显示继续复习并可回到上次图片', async ({ page }) => {
  await openApp(page, '#/gross');
  const gross = atlas(page, 'gross');
  await waitViewer(page, '#page-gross [data-viewer]');
  const targetId = orderedIds(GROSS_ROWS).find((id) => id !== orderedIds(GROSS_ROWS)[0]);
  const targetName = BOOK[targetId].name;
  await selectByName(page, 'gross', targetName);
  await waitViewer(page, '#page-gross [data-viewer]');
  const history = await page.evaluate(() => window.__pathonova.history);
  expect(history.length).toBeGreaterThanOrEqual(2);
  const storage = await page.evaluate(() => Object.fromEntries(Object.entries(localStorage)));
  expect(Object.keys(storage).sort()).toEqual(['pathonova-study:history']);
  expect(storage['pathonova-study:history']).toMatch(/^\[\d+(,\d+)*\]$/);
  await page.locator('.nav-home').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await expect(page.locator('#home-visited')).toHaveText(`已浏览 ${new Set(history).size} / ${ATLAS.length} 张`);
  await expect(page.locator('#resume-label')).toHaveText('继续复习');
  await expect(page.locator('#resume-target')).toContainText(`大体 / ${targetName}`);
  await page.locator('#resume-btn').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'gross', { timeout: 6000 });
  await expect(gross.locator('[data-title]')).toHaveText(targetName);
  await waitViewer(page, '#page-gross [data-viewer]');
  await page.locator('.nav-home').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
  await page.reload();
  await page.waitForSelector('#app[data-ready="true"]');
  await expect(page.locator('#home-screen')).toBeVisible();
  await expect(page.locator('#resume-label')).toHaveText('继续复习');
  await expect(page.locator('#resume-target')).toContainText(targetName);
  await expect(page.locator('#home-visited')).toHaveText(`已浏览 ${new Set(history).size} / ${ATLAS.length} 张`);
  await page.locator('#resume-btn').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'gross', { timeout: 6000 });
  await expect(gross.locator('[data-title]')).toHaveText(targetName);
  await waitViewer(page, '#page-gross [data-viewer]');
});
