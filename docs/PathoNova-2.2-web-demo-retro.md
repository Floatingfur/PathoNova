# 项目完成总结：PathoNova 2.2 网页演示

## 目标

为 PathoNova 2.2 系列做一套免下载、点开链接即可体验全部公开功能的网页演示，用于在 GitHub 上展示。必须满足“本地数据不可上传”：用户选择的本地图片只在本机处理；本地课程图谱、私有模型、训练资料与课程图片不得进入网页或上传到托管。

## 结果

- **在线地址已上线：** <https://floatingfur.github.io/PathoNova/>（GitHub Pages，`gh-pages` 分支，HTTPS 强制开启，状态 `built`）。
- **GitHub 入口已回写：** 根 `README.md` 顶部增加「在线体验网页演示」与首屏预览；仓库 Homepage 已设为上述地址，仓库描述补充「另提供免下载网页演示」。
- **范围与公开免费版一致：** 2.2 公开发布免费版（当前桌面为 2.2.1）的七个入口全部实现：
  1. 星图首页：Canvas 2D 程序化星空、七个旋涡星系、视差、悬停环、星尘汇聚与页面展开、31 条医学年表、暂停动画与 11 段原版界面音效。
  2. 大体标本相册。
  3. 病理切片相册（与大体状态完全独立）。
  4. 单图浏览。
  5. 双图对照（两栏独立）。
  6. 使用指南（操作、快捷键、隐私边界、范围说明、公开署名抽屉）。
  7. 大体自测 + 切片自测（文件名遮罩状态机与随机抽题）。
- **全部功能细节：** 选择图片、选择文件夹（递归子目录）、拖入文件/文件夹、去重、文件名筛选、无结果提示、随机自测、遮住/显示文件名、切图自动重新隐藏、上一张/下一张、键盘翻图、清空列表不删除原图、示例图重载、单图/双图鼠标滚轮与触摸双指缩放、拖动平移、双击/按钮/键盘复位、JPEG/PNG/BMP/WebP/TIFF（TIFF 首页本地解码）、损坏图片错误态、响应式手机卡片与纵向布局。
- **本地数据边界：**
  - 未使用、读取、复制或上传 `models/study`、本地课程图谱、ONNX 权重、训练数据、课程 PDF 或任何本地图片清单；`gh-pages` 只有公开静态站点 45 个文件。
  - 8 张内置示例图全部来自 Wikimedia Commons 公开许可素材（4 张大体、4 张镜下，合计约 1.94 MB，主图宽 1280–1600 px、单张 < 700 KB）；逐张署名、许可链接、来源与改动说明在 `web/public/demo/CREDITS.md` 和 `credits.json`。
  - 页面没有后端、账号、统计脚本、第三方字体、CDN 或外部资源请求。CSP 设为 `default-src 'self'`、`connect-src 'self'`、`form-action 'none'`、`object-src 'none'`。
  - 本地图片通过 `File` + `URL.createObjectURL` / `File.arrayBuffer()` 在标签页内存解码；不写入 `localStorage`、`sessionStorage`、IndexedDB 或 Cache Storage，刷新/关闭即清空。
  - 唯一持久化数据：`localStorage['pathonova-demo:sound']`（`1`/`0`），与桌面版“只记音效开关”一致。
- **未包含（按公开免费版边界）：** AI 识别、批量识别、数据与评测、课程图谱和模型权重。公开免费版本身不含这些；演示不生成诊断、不模拟识别结果，指南和 README 均明确说明。没有把研究版能力伪装成免费版功能。

## 验证

- **端到端测试：** `web/npm test`（Playwright 1.66 + 本机 Microsoft Edge，headless），**27 passed / 0 failed，37.3s**。覆盖：
  - 星图七入口、转场、暂停、音效偏好、深链与键盘快捷键；
  - 双相册导入、去重、筛选、自测状态机、匿名列表与答案不泄漏、文件夹递归；
  - JPEG/PNG/BMP/WebP/TIFF 单图解码、多页 TIFF 只取 400×300 首页、损坏图片错误态；
  - 单图/双图的缩放、平移、复位、独立清空、双文件填充、拖拽；
  - 390×844 手机、768×900 平板、1280×800/1440×900 桌面：不重叠、不横向溢出、主要控件可见；
  - 隐私：所有请求仅同源 GET，导入/缩放/自测/TIFF 后无额外外联（Chromium 仅把内存中的 `blob:` 报告为请求）；CSP 实际阻断发往 `https://example.com` 的 POST；浏览器存储为零（仅音效偏好）；刷新后本地图片全部消失、示例库恢复；
  - 静态审计：`web/public` 无外联脚本/样式/字体、无统计代码、无 `.onnx/.npz/...` 模型或私有路径。
- **公网实测：** Playwright 打开 <https://floatingfur.github.io/PathoNova/>，等待全部 5 个查看器加载为示例图，无 console error / warning / 失败请求；动画转场、相册元信息、自测揭题、本地上传 PNG、135% 缩放、指南署名均正常。共 37 个请求，全部 GET、同源，外部请求 0；本地上传后无携带文件内容的网络请求，`localStorage` 为空。
- **部署一致性：** 本地 `web/public` 与远端 `origin/gh-pages` 的 45 个文件逐一一致；网页实现与部署说明已推送至 `main`（代码提交最高为 `4f17902`，收尾文档随后单独提交）。
- **截图：** 1440×900 的首页、自测相册、双图对照、指南，以及 780×1918（DPR 2）手机首页均已人工查看并存入 `docs/web-demo-*.png`；`og-cover.jpg` 由最终首页截图生成。

## 交付物

| 路径 | 内容 |
| --- | --- |
| <https://floatingfur.github.io/PathoNova/> | 线上演示（`gh-pages` 分支，45 个静态文件，约 5.46 MB） |
| [`web/public/`](../web/public/) | 可独立部署的完整站点（HTML/CSS/JS/本地音效/UTIF/示例图/署名） |
| [`web/README.md`](../web/README.md) | 范围、功能对照、隐私模型、快捷键、开发/测试/发布说明与预览图 |
| [`web/tests/`](../web/tests/) | 27 条 Playwright E2E 测试与合成测试色卡（`SYNTHETIC TEST IMAGE / NOT MEDICAL`） |
| [`web/scripts/deploy-pages.ps1`](../web/scripts/deploy-pages.ps1) | 只发布 `web/public/` 到 `gh-pages` 的脚本（含 `-Direct` 代理绕过与安全拦截） |
| [`web/scripts/capture-docs.mjs`](../web/scripts/capture-docs.mjs) | 可复现地重拍文档截图 |
| [`README.md`](../README.md) | 根入口增加网页演示链接、说明与首屏图 |
| [`docs/web-demo-home.png`](web-demo-home.png) 等 5 张 | 桌面/手机预览截图 |
| [`web/public/demo/CREDITS.md`](../web/public/demo/CREDITS.md) | 8 张公开许可示例图的逐项署名、许可链接、原图与改动说明 |
| [`docs/PathoNova-2.2-web-demo-retro.md`](PathoNova-2.2-web-demo-retro.md) | 本总结 |

主要提交：`2e57505 Add PathoNova 2.2 full-feature web demo`、`196ac21 Make Pages deploy script robust on Windows PowerShell`、`4f17902 Document Windows command for Pages deployment`；部署分支首提交 `cb735ea Deploy PathoNova 2.2 web demo`。

## 遗留与风险

- **未包含研究版 AI/图谱功能（有意不做）：** 受“本地数据不可上传”与公开免费版边界约束；如果以后要做识别演示，需先决定采用可公开再分发的模型/数据，并单独评审医疗误导与许可风险。
- **示例图仅为演示：** 8 张公开许可图片不具备本机课程图谱的覆盖度；自测答案为 `credits.json` 的 `displayName`，与真实病例/诊断无关，不能用于临床。
- **TIFF 支持边界：** UTIF.js 覆盖常见基线 TIFF（测试的 LZW 单页/多页均通过），极端压缩或超大图会落到「图片无法读取」错误态，不上传也不回退远端。数字全切片（SVS 等）仍需先在桌面/其他工具导出普通图片。
- **浏览器/设备边界：** 文件夹拖拽递归依赖 `webkitGetAsEntry`（现代 Chromium/Edge/Firefox/Safari 桌面版可用；测试实际覆盖 Chromium 文件/目录选择器与合成拖拽）；移动端触摸双指缩放代码已实现，但自动化只验证了手机布局、点击、缩放按钮与状态机，未在真实手机上做多指手势测试。
- **部署网络注意点：** 本机 Git 全局配置了失效代理 `127.0.0.1:12450`，GitHub HTTPS 直连也不稳定；本次 `main` 最终经 SSH 443 推送，`gh-pages` 通过部署脚本 `-Direct` 推送。脚本默认行为未改，只是提供绕过开关；下次在本机部署可用 `-Direct`，若 HTTPS 仍失败可走 SSH。
- **依赖更新：** 测试使用已安装的 Edge 稳定版；全新 Linux 环境需按 `web/README.md` 改用 Playwright Chromium。没有配置 CI 工作流（当前 GitHub OAuth token 无 `workflow` scope，也不必要），全部测试可本地一条命令复现。

## 经验教训

1. **先核对“公开版/本地研究版”的边界，再动手做“全功能”。** 公开仓库的 2.2.1 免费版本身不含 AI 与图谱；把浏览器演示忠实对齐到公开免费版，既满足“所有功能可体验”，又天然规避了上传私有图谱/模型的红线。
2. **隐私不能只写成口号。** 将无后端、同源 CSP、不写存储、仅音效键、静态文件禁入清单与 E2E 网络监听结合；其中真实测试捕获并修复了两个隐蔽点：TIFF 在 `decodeImage` 之前没有 `width/height`（应读 `t256/t257`），以及图片查看器的 `pointerdown.preventDefault()` 误伤内部缩放工具条按钮。
3. **视觉与交互要分离验收。** 先用合成色卡跑通布局和状态机，再用真实公开图片替换素材重拍截图；人工查看桌面与手机截图，能发现自动断言覆盖不到的密度、留白与层次问题。
4. **地图/星图这类“气氛即产品”的页面值得投入 Canvas 2D 程序化绘制。** 不依赖任何图片纹理或 WebGL 扩展，既保持小体积和可移植性，又能保留原版的旋转星系、视差与星尘转场。

## 路由反馈

任务起始调用了 `skill-router`，未命中某个单一实现 skill（网页交付属通用实现），后续在其建议的收尾阶段加载并执行了 `project-retro`；`skill-router` 与 `project-retro` 均有效。并行使用了 2 个子代理完成“桌面原版截图取证”与“公开许可示例图搜集/署名”，主代理负责架构、代码、测试、发布与最终验收；建议 `skill-router` 未来可增加“公开静态站/在线 Demo”一类路由建议（通用实现 + 发布/隐私检查）。
