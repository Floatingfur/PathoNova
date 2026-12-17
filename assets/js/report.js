const EVAL_LABELS = [
  ['router_test', '自动区分切片与大体', true],
  ['photos', '课程切片 · 按拍摄组留出', true],
  ['gross_test', '大体 · 按标本组留出', true],
  ['gross_exam', '其中 · 考试资料大体', true],
  ['micro_test', '全部常规镜下测试图', true],
  ['normal', '正常参考 · 按原片留出', false],
  ['wsi_overview', 'TCGA · 仅用全景图', true],
  ['wsi_bag', 'TCGA · 全景及局部', true],
  ['hiesd', 'HiESD · 补样后按患者复测', true],
  ['colon', 'CRC-VAL · 结肠局部', true]
];

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'class') node.className = value;
    else if (key === 'html') node.innerHTML = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

function link(href, text) {
  return el('a', { href, target: '_blank', rel: 'noopener noreferrer' }, text);
}

export class ReportPage {
  constructor(app, { book, atlasRows }) {
    this.app = app;
    this.book = book;
    this.atlasRows = atlasRows;
    this.page = document.getElementById('page-report');
    this.body = document.getElementById('report-body');
    this.loaded = false;
    this.data = null;
  }

  async onShow() {
    if (this.loaded) return;
    await this.render();
  }

  async render() {
    try {
      const response = await fetch('./demo/report.json', { cache: 'force-cache' });
      if (!response.ok) throw new Error('report unavailable');
      this.data = await response.json();
    } catch {
      this.body.replaceChildren(el('p', { class: 'report-note' }, '评测记录暂不可用，请刷新重试。'));
      return;
    }
    this.loaded = true;
    const data = this.data;
    const ev = data.evaluation || {};
    const atlasIds = new Set(this.atlasRows.map((r) => r.id));
    const micro = data.models?.micro || { classes: 34 };
    const gross = data.models?.gross || { classes: 96, single_group: 40 };
    const update = data.gross_update || {};
    const prev = data.previous_gross?.gross_test || {};
    const after = ev.gross_test || {};
    const nodes = [];

    nodes.push(el('h2', {}, '本地数据与评测'));
    nodes.push(el('p', {}, `本网页演示图谱收录 ${atlasIds.size} 个病变、${this.atlasRows.length} 张公开许可示例图，用于还原研究版 2.2 的目录、要点、配对与自测交互。桌面研究版原有 122 类、967 张本地图片（含课程照片与考试资料）；按照“本地数据不上传”的要求，这些本地课程图片、私有索引和训练原图没有进入网页，也没有上传到托管平台。以下为桌面研究版随附评测记录。`));
    nodes.push(el('p', {}, `图谱内容按教材整理，供期末复习。演示图中没有存疑题签；桌面版中存疑的图片会保留题名并注明需核对，不作为可靠训练标签。`));
    nodes.push(el('p', {}, `模型原本支持 ${micro.classes} 个镜下类别（含正常对照）和 ${gross.classes} 个大体类别。大体中有 ${gross.single_group} 类只有一组训练来源，仅适合相似图检索；待核对图片不作为可靠训练依据。`));

    const rows = [];
    for (const [key, label, withTop3] of EVAL_LABELS) {
      const r = ev[key];
      if (!r || typeof r.n !== 'number') continue;
      rows.push(el('tr', {},
        el('td', {}, label),
        el('td', {}, r.classes ?? '—'),
        el('td', {}, `${r.correct} / ${r.n}`),
        el('td', {}, `${(r.top1 * 100).toFixed(1)}%`),
        el('td', {}, withTop3 ? `${(r.top3 * 100).toFixed(1)}%` : '—')
      ));
    }
    const table = el('table', { class: 'report-table' },
      el('thead', {}, el('tr', {}, ...['任务', '测试类别数', '首选正确', '首选命中率', '前三命中率'].map((h) => el('th', {}, h)))),
      el('tbody', {}, ...rows)
    );
    nodes.push(el('h3', {}, '留出结果'));
    nodes.push(table);

    const normalText = `镜下留出集的 ${(ev.micro_test?.n || 0) - (ev.micro_test?.normal_n || 0)} 张病变图中，${ev.micro_test?.false_normal ?? '—'} 张被排在正常对照首位。` +
      (ev.colon ? `另测结肠局部图，${ev.colon.missed_normal} / ${ev.colon.normal_n} 张正常黏膜被判为病变，${ev.colon.false_normal} / ${ev.colon.n - ev.colon.normal_n} 张腺癌被判为正常。` : '');
    nodes.push(el('p', {}, normalText));
    nodes.push(el('p', {}, '正常只指图中所选区域形态正常，不能排除病变。结果是候选排序，不能用于临床诊断。'));
    nodes.push(el('p', {}, '首次跨来源测试中，HiESD 的 10 张胃腺癌缩略图首选均未命中。补充不同患者训练图后在同一批测试图上复测，不能代表全新来源的准确率。'));
    nodes.push(el('p', {}, '结肠局部图采用本次复核后补充了 NCT 训练图的版本。来源与计数详见随附评测报告。'));
    nodes.push(el('p', {}, '除类型识别一项外，评测预先指定大体或切片。全景与多视野两行来自相同病例，分别计分。测试集不代表所有病变，尤其是仅有一组来源的类别。课程图可能来自同一教学玻片，仍可能存在细小圈画。不同器官、倍率和染色会影响识别。'));

    if (update.added) {
      const missingNames = (update.missing || []).map((k) => this.book[k]?.name || k).join('、');
      nodes.push(el('h3', {}, '大体标本 · 版本对照'));
      nodes.push(el('p', {}, `桌面研究版补入 ${update.added} 张有许可记录的公开标本，覆盖 ${update.diseases} 个考试病变。同一批 ${after.n ?? 58} 张留出图，首选正确从 ${prev.correct ?? 19} 张增加到 ${after.correct ?? 22} 张，前三命中从 ${Math.round((prev.top3 ?? 0) * (prev.n ?? 58))} 张变为 ${after.correct3 ?? 39} 张。评测没有提供部位或图谱题签。样本较少，跨标本仍易混淆。`));
      nodes.push(el('p', {}, `大体选择 DINOv2 Base 与 Large 两种视觉特征，联合中文教材要点和近邻分数。锁定参数后将原大体验证图并回拟合。切片模型和自动分型沿用原版。已知器官时可在手动大体模式中选择部位。原题匹配单独显示，不计入正确率。`));
      nodes.push(el('p', {}, `以下 ${(update.missing || []).length} 项仅可在图谱中复习，模型不提供该大体类别的独立判断：${missingNames}。`));
    }

    nodes.push(el('h3', {}, '图文模型与依据'));
    nodes.push(el('p', {}, '镜下识别使用 Lunit DINO 病理编码器与 DINOv2-S 共同提取全图及局部特征。使用中文 CLIP 编码病名和书中形态要点，训练图像分类及图文对齐映射。模型缺失时停用识别，不生成模拟结果。'));
    nodes.push(el('p', {}, '《病理学》第 10 版 · 卡片页码采用纸书页码。少数项目仅有教材通用描述。分点供记忆，课程评分以老师要求为准。'));

    nodes.push(el('h3', {}, '网页演示的范围与隐私'));
    nodes.push(el('div', { class: 'report-callout' },
      el('strong', {}, '切片识别已在本机运行：'), ' 网页演示将原切片分支的两路编码特征、语义锚点与近邻排序搬到浏览器中执行；你选择的图片只在本标签页内解码和计算，不上传、不落盘，刷新即清空。',
      el('br'),
      el('strong', {}, '未加载的部分：'), ' 大体识别分支依赖 1.5 GB 级双编码器，SVS 等数字全片原生读取依赖 OpenSlide，两者未进入网页演示；网页保留原版控件与说明，不伪造识别结果。图谱与自测使用 8 张公开许可示例图，不包含本地课程图谱。'
    ));
    nodes.push(el('p', {}, '网页演示仅在本机保存两类不含图片的数据：音效开关与已浏览的演示图谱编号。页面没有统计脚本、第三方字体或外部 CDN 请求。'));

    nodes.push(el('h3', {}, '来源与使用'));
    nodes.push(el('p', {}, '仅供个人非商业课程复习，图片在本机处理。未获许可请勿分发课程资料、程序包或训练图像。'));
    nodes.push(el('p', { class: 'report-credits' }, '技术与数据来自 ',
      link('https://github.com/lunit-io/benchmark-ssl-pathology', 'Lunit'), '、',
      link('https://huggingface.co/facebook/dinov2-small', 'Meta DINOv2'), '、',
      link('https://huggingface.co/OFA-Sys/chinese-clip-vit-base-patch16', 'Chinese-CLIP'), '、',
      link('https://www.proteinatlas.org/learn/dictionary/normal', 'Human Protein Atlas'), '、',
      link('https://portal.gdc.cancer.gov/', 'TCGA Research Network / GDC'), '、',
      link('https://doi.org/10.6084/m9.figshare.28919840.v1', 'HiESD'), '、',
      link('https://zenodo.org/records/1214456', 'NCT-CRC / CRC-VAL'), '、Wikimedia Commons 及其他开放素材。演示示例图的逐张署名与许可见 ',
      link('./demo/CREDITS.md', '示例图署名'), '。'
    ));
    nodes.push(el('p', { class: 'report-credits' }, '部分训练素材来自美国 CDC 公共卫生图片库（PHIL），可在官网免费获取。引用不代表 CDC、ATSDR、HHS 或美国政府对本软件的认可或推荐。Lunit 预训练编码器按 Lunit Public License 限非商业使用；DINOv2 编码器按 Apache-2.0 使用；详细许可见网页模型目录的 licenses 文件夹。'));

    this.body.replaceChildren(...nodes);
  }
}
