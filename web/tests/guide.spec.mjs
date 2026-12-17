import { test, expect } from '@playwright/test';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { openApp, PROJECT, MANIFEST } from './helpers.mjs';

test('使用指南解释全部功能、隐私边界、演示范围与示例署名', async ({ page }) => {
  await openApp(page, '#/guide');
  const guide = page.locator('#page-guide');
  await expect(guide).toBeVisible();
  await expect(page.locator('.nav-tab[data-tab="guide"]')).toHaveClass(/is-active/);
  await expect(page.locator('#guide-heading')).toHaveText('本地读片指南');
  await expect(guide).toContainText('相册与自测');
  await expect(guide).toContainText('浏览与对照');
  await expect(guide).toContainText('你的图片，不出浏览器');
  for (const phrase of ['选择图片', '选择文件夹', '随机自测', '显示文件名', '结束自测', '清空列表', '滚轮', '左栏或右栏', 'JPEG、PNG、BMP、WebP、TIFF', '子目录']) {
    await expect(guide).toContainText(phrase);
  }
  // Privacy claims and the scope note must stay explicit and consistent.
  for (const phrase of [
    '不上传', '不落盘', '刷新或关闭标签页后自动清空', '只在本机记住音效开关',
    '页面没有统计脚本、外部字体或第三方资源请求',
    '公开免费版本身不包含 AI 识别、批量识别、数据与评测或课程图谱',
    '本地研究资料、课程图片和模型权重不会上传到网页',
    '不生成诊断，也不模拟识别结果',
    '不能用于临床诊断'
  ]) {
    await expect(guide).toContainText(phrase);
  }
  await expect(guide.locator('a[href*="github.com/Floatingfur/PathoNova/releases/latest"]')).toHaveAttribute('rel', /noopener/);
  await expect(page.locator('#page-foot')).toContainText('图片只在本机打开');

  // Credits drawer: sources, authors and licenses for all shipped demo images.
  await expect(page.locator('#credits-count')).toHaveText(`${MANIFEST.length} 张 · 公开许可`);
  await expect(page.locator('#credits-details')).not.toHaveAttribute('open', '');
  await page.locator('#credits-details summary').click();
  await expect(page.locator('#credits-details')).toHaveAttribute('open', '');
  const creditItems = page.locator('#guide-credits li');
  await expect(creditItems).toHaveCount(MANIFEST.length);
  const creditText = await page.locator('#guide-credits').innerText();
  for (const entry of MANIFEST) {
    expect(creditText).toContain(entry.titleZh || entry.file);
    expect(creditText).toContain(entry.license);
    expect(creditText).toContain(entry.author);
  }
  const links = page.locator('#guide-credits li a');
  await expect(links).toHaveCount(MANIFEST.filter((entry) => entry.sourcePage && /^https?:\/\//.test(entry.sourcePage)).length);
  for (let i = 0; i < await links.count(); i += 1) {
    await expect(links.nth(i)).toHaveAttribute('target', '_blank');
    await expect(links.nth(i)).toHaveAttribute('rel', 'noopener noreferrer');
  }
  const fullCredits = page.locator('#guide-credits a.credits-link');
  await expect(fullCredits).toHaveAttribute('href', './demo/CREDITS.md');
  const creditsPath = join(PROJECT, 'public', 'demo', 'CREDITS.md');
  expect(existsSync(creditsPath)).toBe(true);
  const creditsMd = readFileSync(creditsPath, 'utf8');
  for (const entry of MANIFEST) {
    expect(creditsMd).toContain(entry.file);
    expect(creditsMd).toContain(entry.license);
  }
});

test('使用指南可通过顶部导航与返回星图往返', async ({ page }) => {
  await openApp(page);
  await page.locator('#motion-toggle').click();
  await page.locator('.star-node[data-star="4"]').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'guide');
  await expect(page.locator('#page-guide')).toBeVisible();
  await page.locator('.nav-tab[data-tab="double"]').click();
  await expect(page.locator('#page-double')).toBeVisible();
  await page.locator('.nav-tab[data-tab="guide"]').click();
  await expect(page.locator('#page-guide')).toBeVisible();
  await page.locator('.nav-home').click();
  await expect(page.locator('#app')).toHaveAttribute('data-page', 'home');
});
