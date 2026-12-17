// Renders the original Qt Evidence card using safe DOM construction.
export function renderEvidence(container, {
  title = '',
  card = null,
  kind = 'micro',
  note = '',
  hide = false,
  promptTitle = '先看图，默写依据',
  promptText = '想好病名后，按形态、分布和结构变化逐点回忆。'
} = {}) {
  if (!container) return;
  const inner = document.createElement('div');
  inner.className = 'evidence-scroll-inner';
  if (hide) {
    const h = document.createElement('p');
    h.className = 'evidence-prompt-title';
    h.textContent = promptTitle;
    const p = document.createElement('p');
    p.className = 'evidence-prompt-text';
    p.textContent = promptText;
    inner.append(h, p);
    container.replaceChildren(inner);
    container.scrollTop = 0;
    return;
  }
  if (!card) {
    const p = document.createElement('p');
    p.className = 'evidence-prompt-text';
    p.textContent = '暂无该候选的教学要点。';
    inner.appendChild(p);
    container.replaceChildren(inner);
    return;
  }
  if (title) {
    const h = document.createElement('h4');
    h.className = 'evidence-title';
    h.textContent = title;
    inner.appendChild(h);
  }
  const points = Array.isArray(card[kind]) ? card[kind] : [];
  const isNormal = /正常/.test(card.name || '');
  const heading = document.createElement('h5');
  heading.className = 'evidence-heading';
  heading.textContent = points.length
    ? (isNormal ? '正常对照' : `${kind === 'micro' ? '镜下' : '大体'}诊断依据`)
    : '暂无依据';
  inner.appendChild(heading);
  points.forEach((text, index) => {
    const row = document.createElement('div');
    row.className = 'evidence-item';
    const num = document.createElement('span');
    num.className = 'evidence-num';
    num.textContent = String(index + 1).padStart(2, '0');
    const body = document.createElement('span');
    body.className = 'evidence-text';
    body.textContent = text;
    row.append(num, body);
    inner.appendChild(row);
  });
  const pages = card[`${kind}_pages`] || '';
  if (points.length) {
    const cite = document.createElement('div');
    cite.className = 'evidence-cite';
    cite.textContent = pages
      ? `《病理学》第 10 版 · 第 ${pages} 页`
      : (card.demo ? '演示图谱教学要点 · 仅作课程复习参考' : '教学要点整理 · 仅作课程复习参考');
    inner.appendChild(cite);
  }
  if (card.chapter) {
    const chapter = document.createElement('div');
    chapter.className = 'evidence-cite';
    chapter.textContent = card.chapter;
    inner.appendChild(chapter);
  }
  for (const extra of [card[`${kind}_note`] || '', note || '']) {
    if (!extra) continue;
    const p = document.createElement('div');
    p.className = 'evidence-note';
    p.textContent = extra;
    inner.appendChild(p);
  }
  container.replaceChildren(inner);
  container.scrollTop = 0;
}

export function chapterSortKey(chapter = '') {
  const numerals = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二', '十三', '十四', '十五', '十六', '十七', '十八', '十九', '二十'];
  const prefix = chapter.split('章')[0];
  const num = prefix.replace(/^第/, '').replace(/^正常组织学.*/, '');
  const idx = numerals.indexOf(num);
  return idx >= 0 ? idx : (chapter.includes('正常组织') ? 98 : 99);
}
