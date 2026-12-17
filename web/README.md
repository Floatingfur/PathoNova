# PathoNova 2.2 研究版网页演示

按**本地研究版 2.2** 的界面、排版、音效与功能重做的浏览器演示。打开链接即可进入星图，复习图谱、做随机自测、查看原版「诊断依据」，并**在浏览器本机真实运行切片识别**——不需要下载或安装软件，本地选择的图片不上传。

**在线体验：** <https://floatingfur.github.io/PathoNova/>

## 界面预览

| 星图首页（1340×832，同原版默认尺寸） | 大体 / 病理切片图谱与诊断依据 |
| --- | --- |
| ![星图首页](../docs/web-demo-home.png) | ![病理切片图谱](../docs/web-demo-atlas.png) |
| **自测：遮住整套答案** | **图像识别：本机切片模型真实候选** |
| ![自测遮住答案](../docs/web-demo-quiz.png) | ![切片识别结果](../docs/web-demo-recognize.png) |
| **批量识别** | **数据与评测** |
| ![批量识别结果表](../docs/web-demo-batch.png) | ![数据与评测](../docs/web-demo-report.png) |

手机宽度下星图排成不重叠的卡片，图谱、识别、批量表与评测改为纵向布局：[查看手机预览](../docs/web-demo-mobile.png)。

## 与原版一致的七入口

本地研究版 2.2 不是公开免费版；顶部五项与星图七入口均按研究版还原，没有上一版的「单图浏览 / 双图对照 / 使用指南」。

| 入口 | 已还原的原版能力 |
| --- | --- |
| 星图首页 | 全出血七旋涡星图；按原版坐标和星系主色绘制；鼠标视差、悬停弧环、点击星尘汇聚与页面展开；右上音效/暂停；左下「开始复习 · 大体标本」→ 有记录后变「继续复习 · 类型 / 病名」；中间医学年表；右下「已浏览 n / 全部张」；原版 11 段 WAV 音效与 `Ctrl + M` / `Alt + Home` |
| 大体标本 | 左侧「大体目录」292px 白卡：病名/别名/大体特征搜索、教材章节下拉、资料类别下拉、病名列表、清空筛选；右侧白卡：章节、随机自测、遮住答案、病名、位置、上一张/下一张、深色查看器、配对按钮与提示、诊断依据卡、来源/状态元信息与复位按钮、同病变缩略图带 |
| 病理切片 | 与大体完全独立的目录与状态；搜索占位为「搜索病名、别名或镜下特征」；「查看对应大体标本」/「返回原切片」配对预览；镜下诊断依据、教材页码与章节 |
| 图像识别 | 原版布局：标题 + 模式下拉 + 部位下拉（大体模式）+ 选择图片 + 粘贴图片 + 重新识别 + 导出报告；状态行；左侧匹配横幅/图片查看器/滚轮缩放/复位；右侧「模型候选」5 行、琥珀色复核提示、带编号要点的诊断依据卡、「对照本地考试图」/「查看本地图谱」；`Ctrl + V` 粘贴 |
| 批量识别 | 标题 + 模式/部位 + 添加图片 + 选择文件夹 + 清空 + 停止 + 导出 CSV；状态行；原版七列宽表（序号、文件名、类型、课程原图匹配、模型首选、其他候选、复核提示），自动逐张识别、可停止、双击任意行进入大图与教材依据；CSV 带 BOM，文件名做了公式注入防护 |
| 数据与评测 | 由研究版随附评测指标渲染的完整长报告：留出结果表 10 行、大体版本对照、图文模型与依据、来源与许可、数据边界说明；可滚动阅读 |
| 大体自测 / 切片自测 | 从星图直接进入对应图谱并从可自测图片中随机抽题；**盲测隐藏整套答案**：左目录、缩略图带、配对按钮全部隐藏，标题改为「请判断病变并默写依据」，副标改为「大体标本 / 病理切片 · 看图自测」，右栏仅留「先看图，默写依据」和回忆提示；查看器扩展占满；点「查看答案」恢复完整正常态 |

图谱与识别页都支持 `←` / `→` 翻图、滚轮/双指缩放、拖动平移、双击或复位按钮恢复完整视野。图片查看器去掉了上一版新增的悬浮工具条，与原版一致。

## 切片识别是真的：在本机浏览器运行

**不发送图片、不调用云端 API、不伪造结果。** 识别链直接移植自本地研究版 `src/study_engine.py` 与 `study_vision.py`：

1. 读图后生成 6 个 224×224 视图：全图、水平翻转、4 个 60% 局部窗（`(y,x)=(0,0),(0,.4),(.4,0),(.4,.4)`）。
2. 两个原编码器——Lunit DINO ViT-Small（病理自监督）与 DINOv2-Small——各输出 6×768；按原版 `pool` 得到 1536 维，拼接成 3072 维。
3. 按原版 `combine` 做中心化、分块归一、gain 与整体归一。
4. `micro` 头（34 类，含正常对照；851 条样本记忆）按原版 `ranking` 融合线性分类、中文语义锚点、近邻最大值得到候选；`router` 头用同一套算法自动区分 gross / micro。
5. `overview` 模式按原版在 160×160 像素上检测染色组织范围，若明显小于全图则再嵌入裁剪区域并按 .65/.35 混合。

随站点静态发布（全部同源加载，首次进入识别页才惰性下载）：

| 文件 | 说明 | 大小 |
| --- | --- | --- |
| `public/models/lunit.int8.onnx` | Lunit DINO ViT-Small，动态 per-channel INT8（MatMul 权重 INT8，激活动态量化，其余算子 FP32） | 23.45 MB |
| `public/models/dinov2.int8.onnx` | DINOv2-Small，同量化方案 | 23.48 MB |
| `public/models/heads.bin` | 原版 `micro.npz` / `router.npz` 的推理所需数组；memory/coef/anchors 为 float16，center/gain 为 float32 | 11.72 MB |
| `public/models/manifest.json` | 格式、数组偏移、维度、SHA-256、原权重指纹、量化说明 | 小 |
| `public/assets/vendor/ort/` | ONNX Runtime Web 1.31.1 的 WASM-only 本地构建（无 CDN） | 14.9 MB |
| `public/assets/js/engine.js` | 浏览器推理、预处理、pool/combine/ranking、overview 裁剪、取消信号与进度 | ~43 KB |

- 实测环境：Microsoft Edge / Windows / 普通 HTTP 静态服务（无 COOP/COEP），单线程 WASM；首次加载模型约 1.2–1.7 秒（本地静态服务；公网取决于下载 58.7 MB 的速度），单张切片识别约 **3.5–4.3 秒**（含解码与双编码器推理）。模型与 ORT 由浏览器 HTTP 缓存/已加载会话复用，后续识别不重复下载。
- **精度与量化差异：** 4 张公开许可示例 micro 图在浏览器量化模型上的 Top-1 与原版 FP32 基线 **4/4 一致**；另外 6 张本地测试 micro 图（验证过程用，不入库）在对齐重采样后 Top-1 **6/6 一致**。首选排序分相对 FP32 的偏移约 0.002–0.05，个别样本 Top-5 的中间顺序可能改变；`overview` 在原本就低 margin 的弱样本上量化后可能翻转首选（原版自身也标为 weak）。评分是排序分，不是校准概率。**原模型本身的错误也会如实保留**：例如公开的脂肪瘤 H&E 示例，原版 FP32 与本机模型同样首选「胃印戒细胞癌」（分数约 0.64，weak，领先仅约 0.006），本地原图匹配仍正确指向脂肪瘤。量化方式、结果与验证记录见 [`public/models/NOTICE.md`](public/models/NOTICE.md) 与 [`MODEL_VERIFICATION.md`](MODEL_VERIFICATION.md)。
- **许可：** Lunit DINO 预训练编码器为 Lunit Public License（仅非商业）；DINOv2 为 Apache-2.0；ONNX Runtime Web 为 MIT。许可全文在 `public/models/licenses/`，模型来源、转换和量化记录在 `public/models/NOTICE.md`。本项目免费非商业使用。

## 明确的数据与功能边界

用户上一轮要求“本地数据不可上传”，同时这一轮要求“功能与原版一致并能识别切片”。本实现遵循的边界：

| 项目 | 网页演示 | 桌面研究版 2.2 |
| --- | --- | --- |
| 本地课程图谱 | **不上传**。只内置 11 张 Wikimedia Commons 公开许可示例图（8 个病变、5 张大体 + 6 张切片），用于演示目录、要点、配对、自测与本地原图匹配；逐张署名见 `public/demo/CREDITS.md` | 122 类、967 张本地课程图片（含 312 张隐去标注的自测图）；未进入网页与公开仓库 |
| 图谱页计数 | 动态显示演示图谱的真实数量（5 个病变 · 5 张图 / 5 个病变 · 6 张图） | 108 个病变 · 308 张图 / 33 个病变 · 659 张图 |
| 诊断依据卡 | 模型可返回的 34 个镜下类别 + 演示图谱额外涉及的 5 个类别（4 个大体检出与肝胆汁淤积），共 39 张；含原版短要点、章节与备注 | 124 类完整知识卡 |
| 自动分型与切片识别 | **可用**：量化后的原双编码器 + micro/router 头，在浏览器本机真实运行 | 原 FP32 Lunit + DINOv2-S + 原 heads，CPU |
| 切片 · 全景（overview） | 支持普通栅格图像的原版组织裁剪加权；不是 WSI 读取器 | 支持 OpenSlide 读取 SVS/NDPI 等并取 3–5 个高倍组织区 |
| 大体标本识别 | **未加载**：原版依赖 DINOv2-base 343MB + DINOv2-large 1.21GB 双编码器，远超静态托管与浏览器演示预算。模式与部位下拉保留原版位置，但会如实提示「未加载大体识别模型」，不编造候选 | 可用（96 类，58 张留出集首选 22 张） |
| 批量识别 | 自动逐张本机识别 micro；自动分型判为大体的图片会如实显示该行失败原因，不伪造首选 | micro + gross 全部 |
| 数字全切片文件 | `.svs/.ndpi/.mrxs/.scn/.bif` 不直接读取，请先导出普通图片或全景图 | 通过 OpenSlide 读取 |
| 本地图片类型 | JPEG、PNG、BMP、WebP、TIFF（TIFF 首帧由 UTIF 在内存解为 PNG 后再预览并交给模型；不读取多页/WSI） | 另含 WSI 格式与 OpenSlide 路径 |
| 数据与评测 | 展示桌面研究版随附指标并明确标注；不是当前量化网页模型的重新评测 | 原版随附评测记录 |

我们的判断：在“不公开上传本地 967 张课程图片与私有训练资料”的前提下，可以公开的是（1）公开许可示例图，（2）为让识别功能可真实运行所必需的模型权重转换产物（原编码器与推理头，且已注明许可与限制）。因此网页把**切片识别做成真实可用的功能**，把**本地课程图谱与大体识别大模型留在桌面端**，并在界面、说明与评测页中明确说明，而不是用假候选或假图谱冒充原版。

## 隐私与本地数据

1. **用户图片不出标签页。** 文件选择、文件夹选择、拖拽或粘贴得到的 `File` 在内存中以 Blob URL / `File.arrayBuffer()` 解码；识别与本地原图匹配都在当前标签页的 Canvas 与 WASM 中完成；没有后端接口、没有图片上传、没有 `XMLHttpRequest` / `sendBeacon` / 表单提交。
2. **不落盘图片。** 不写入 localStorage、sessionStorage、IndexedDB 或 Cache Storage；刷新/关闭后图片及其文件名不保留。`<img>` 的 `blob:` 仅存在于本页内存。
3. **只持久化两类非图片数据。** 与桌面版对应：音效开关 `pathonova-demo:sound`，以及已浏览的演示图谱编号 `pathonova-study:history`（纯整数数组，不含文件名、路径或图片；用于原版「已浏览 / 继续复习」）。两键都可在浏览器站点数据中一键清除。
4. **CSP 技术兜底。** `default-src 'self'`；模型、字体、音效、页面资源全部同源；`connect-src 'self' blob:`（`blob:` 仅用于读取本页在内存中生成的 TIFF→PNG 预览，不允许任何外部主机）；`img-src 'self' blob: data:`；`worker-src 'self' blob:`；`script-src 'self' 'wasm-unsafe-eval'`（本机 WASM 推理必需）；`form-action 'none'`、`object-src 'none'`。对外部 `fetch` 的拦截有自动测试验证。站点没有统计、广告、第三方字体或 CDN 请求——首次进入识别页时只会向**同一静态站点**下载公开模型文件。
5. **HTML 报告 / CSV 导出只保存到你的设备。** 由浏览器 Blob 下载，不经过服务器。

自动测试 `tests/privacy.spec.mjs` 会监听真实识别全过程的所有请求、检查只出现同源 GET 静态资源、验证两轮本机识别后没有新的外联、检查 CSP 阻断外部 `fetch`、检查存储与刷新行为。

## 本地开发与测试

环境：Node.js 20+、npm、已安装的 Microsoft Edge（Playwright 使用其稳定版内核）。Windows PowerShell 示例：

```powershell
cd web
npm install
npm run serve                         # http://127.0.0.1:4173
npm test                              # Playwright + Edge 真实浏览器端到端测试
npm test -- tests/recognition.spec.mjs  # 只跑真实切片识别 / 批量识别（较慢）
```

`scripts/build-demo-data.py` 从 `public/demo/credits.json`、11 张公开许可示例图与本地 `models/study/book.json` 的短教学要点生成 `public/demo/{atlas,book,report}.json`。它不复制任何本地课程图片、私有清单或图谱索引。`scripts/make-fixtures.py` 生成测试专用的抽象色卡与损坏文件（`SYNTHETIC TEST IMAGE / NOT MEDICAL`），不属站点资源。`scripts/capture-docs.mjs` 可重拍 `docs/web-demo-*.png`。

测试覆盖（22 条，全部使用真实 Edge）：研究版七入口与五导航、焦点/快捷键；图谱目录、搜索别名/章节/资料筛选、无结果、诊断依据、配对往返、盲测隐藏整套答案与恢复、多图翻页、浏览历史与继续复习；图像查看器滚轮/拖动/双击/复位；真实量化切片模型识别（自动分型、micro、gross 诚实提示、候选切换与依据、本地原图匹配跳转、lookup、导出 HTML、重新识别、损坏图片）；`Ctrl+V` 粘贴；**TIFF 经 UTIF 内存解码后的真实识别与预览**；批量识别全流程、双击详情、CSV 导出与清空；隐私与静态审计；1340×832、768×900、390×844 的桌面/平板/手机布局；11 段原版 WAV 音效可加载。

## 发布

站点发布在 `gh-pages` 分支，内容仅为 `web/public/`（现约 76.5 MB，单文件最大约 23.5 MB；包含公开演示站点及切片识别静态权重）。`gh-pages` 不含测试、依赖、脚本、本地课程图谱或原训练数据。`main` 保留完整源码、测试、文档与模型转换记录（本地 `work/` 仍被忽略）。

```powershell
cd web
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-pages.ps1
# 若本机 Git 配置了失效代理：在末尾追加 -Direct（仅对本次部署生效）
```

在线地址：<https://floatingfur.github.io/PathoNova/>。GitHub 根 README 与仓库 Homepage 均指向该地址。

## 目录

```text
web/
├─ public/                     # 静态站点根目录（gh-pages 发布内容）
│  ├─ index.html
│  ├─ assets/css/app.css       # 研究版原版风格样式
│  ├─ assets/js/               # main / atlas / recognize / batch / report / evidence / viewer / sky / sound / files / engine
│  ├─ assets/sounds/           # 原版 11 段 UI 音效 WAV
│  ├─ assets/vendor/           # UTIF（TIFF）与 ORT WASM（本机切片识别）
│  ├─ assets/app_icon.png, og-cover.jpg, history.json
│  ├─ demo/                    # 11 张公开许可示例图、缩略图、credits、atlas/book/report 演示数据
│  └─ models/                  # 切片模型量化权重、heads.bin、manifest、NOTICE、licenses
├─ scripts/                    # serve / build-demo-data / make-fixtures / capture-docs / deploy-pages
├─ tests/                      # Playwright E2E 与合成测试夹具
├─ playwright.config.mjs
└─ package.json
```

## 许可与免责声明

- 主项目及网页实现：GNU GPL v3.0。网页界面参考本仓库 `src/study_app.py`、`star_home.py`、`galaxy_motion.py`、`star_audio.py` 等研究版源码的可见行为，由 HTML/CSS/Canvas 2D/WASM 独立实现，不依赖 Qt/OpenGL 运行时。
- 切片模型：Lunit DINO（Lunit Public License，非商业）、DINOv2（Apache-2.0）；浏览器运行时：ONNX Runtime Web（MIT）；TIFF：UTIF.js（MIT）。模型与第三方许可全文在 `public/models/licenses/` 和 `public/assets/vendor/UTIF-LICENSE.txt`，转换记录见 `public/models/NOTICE.md`。
- 示例图片：Wikimedia Commons 公开许可素材（Public domain / CC BY / CC BY-SA），逐张作者、来源、许可链接与修改说明见 `public/demo/CREDITS.md` 和 `credits.json`；示例图仅作功能演示，不代表当前病例。
- **仅供病理学课程复习，不能用于临床诊断或排除疾病。** 切片模型只对 34 个训练类别排序，无法可靠排除库外疾病；大体识别、数字全片与全部课程图谱请使用桌面研究版。评测与分数是排序指标，不是校准的临床概率。
