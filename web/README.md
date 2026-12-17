# PathoNova 2.2 网页演示

公开免费版的零安装、全功能网页演示。打开链接即可在浏览器中体验星图首页、大体标本 / 病理切片双相册、文件名自测、单图浏览、双图对照与使用指南。

**在线体验：** <https://floatingfur.github.io/PathoNova/>

## 界面预览

| 星图首页 | 文件名自测 |
| --- | --- |
| ![星图首页](../docs/web-demo-home.png) | ![文件名自测](../docs/web-demo-album.png) |
| **双图对照** | **使用指南** |
| ![双图对照](../docs/web-demo-double.png) | ![使用指南](../docs/web-demo-guide.png) |

手机宽度下星图会排成不重叠的卡片，相册、单图、双图与指南改为纵向布局：[查看手机预览](../docs/web-demo-mobile.png)。

## 这是什么

- 对应 **PathoNova 2.2 系列公开发布的免费版**（当前桌面版为 2.2.1）。七个入口、核心交互与桌面免费版一致。
- 页面完全静态，没有账号、后端接口、数据库、统计脚本、第三方字体或 CDN 请求，所有脚本、样式、图标、音效和示例图都随站点发布。
- **公开发布免费版不含 AI 识别、批量识别、数据与评测、课程图谱与模型权重。** 本地研究资料、私有图谱、模型和课程图片没有进入本仓库的网页目录，也没有上传到网页托管。本演示不提供也不模拟疾病诊断。
- 内置 8 张公开许可的组织学 / 大体标本示例图仅用于让访客立即体验交互；指南中列出作者、许可与来源，完整署名见 [`public/demo/CREDITS.md`](public/demo/CREDITS.md)。示例图仅作教学示意，不能替代真实病例或临床诊断。

## 功能对照

| 入口 | 网页演示能力 |
| --- | --- |
| 星图首页 | 程序化绘制的七旋涡星系、视差、悬停环、点击星尘汇聚与页面展开、31 条医学年表、暂停动画、11 段图标音效 |
| 大体标本 | 独立相册；选择图片 / 选择文件夹 / 拖入文件或文件夹（递归子目录）；按文件名筛选；随机自测；遮住 / 显示文件名；切换图片自动重新隐藏；上一张 / 下一张；清空列表不删除原图 |
| 病理切片 | 与大体相册状态完全独立的第二相册，同样的浏览与自测能力 |
| 单图浏览 | 选择、拖入或点击空画布选图；滚轮 / 双指 / 工具栏 / 键盘缩放；拖动平移；双击、按钮或按 `0` 复位；清空与示例图 |
| 双图对照 | 左右两个完全独立的查看器；一次选两张按先左后右填满；拖到哪栏就替换哪栏；两栏分别缩放、复位与清空 |
| 使用指南 | 操作说明、快捷键、数据边界、本地隐私说明、演示范围说明、公开许可署名抽屉 |
| 大体自测 | 从星图直接进入大体相册随机抽题，立即遮住文件名 |
| 切片自测 | 从星图直接进入切片相册随机抽题，立即遮住文件名 |

支持格式：JPEG、JPG、PNG、BMP、WebP、TIFF（`.tif` / `.tiff`）。TIFF 在浏览器内使用随站点打包的 [UTIF.js](https://github.com/photopea/UTIF.js)（MIT）解码，多页 TIFF 只显示首页；个别浏览器或压缩变体不支持的图片会显示「图片无法读取」，不会上传或回退到远端。数字全切片（SVS 等）请先导出普通图片。

音乐与动画遵循原桌面免费版的设计：`Ctrl + M` 切换音效，`Alt + Home` 或 `Esc` 返回星图，相册中 `←` / `→` 翻图，图片查看区内 `+` / `-` 缩放、方向键平移（放大后）、`0` 复位、`Shift + 方向键` 大步平移。首次访问在支持 `prefers-reduced-motion` 的系统上会从暂停星空开始。

## 隐私模型：图片不出浏览器

1. **本地图片只进入内存。** 通过文件选择、文件夹选择或拖拽得到的 `File` 对象在标签页内用 `URL.createObjectURL` 解码显示，TIFF 用 `File.arrayBuffer()` 本地解码；这些字节不会被 `fetch`、`XMLHttpRequest`、`sendBeacon` 或表单发送，也不会写入 `localStorage`、`sessionStorage`、IndexedDB、Cache Storage 或磁盘。
2. **刷新即清空。** 页面不保存文件路径、文件名列表或图片进度。刷新或关闭标签页后，本地图片列表需要重新添加。
3. **只记一个偏好。** 与桌面版相同，只有音效开关写入 `localStorage` 的 `pathonova-demo:sound` 键（`1` / `0`）。旧内容不保存，演示动画的暂停状态仅在当前页面会话中生效。
4. **技术兜底，而不只是承诺。** 页面通过 Content Security Policy 限制：`default-src 'self'`、`script-src 'self'`、`img-src 'self' blob: data:`、`media-src 'self'`、`connect-src 'self'`、`form-action 'none'`、`object-src 'none'`。即使未来代码误加外联 `fetch`，也会被浏览器拦截。站点没有第三方分析、A/B 测试或广告脚本。
5. **示例图与用户图片分开。** 预置示例图是站点自带的公开许可静态图片，首次打开页面时从同一来源加载；用户导入的本地文件永不离开当前标签页。指南中「不要上传敏感临床图片到任何非受控设备」的一般性建议同样适用，请仅使用你本人有权使用的图片。

上述边界有自动测试覆盖（`tests/privacy.spec.mjs`）：监听所有网络请求、验证仅同源 GET、导入与自测后无新请求、CSP 阻断外联、刷新后仅余音效偏好。

## 本地开发与测试

环境：Node.js 20+、npm、已安装的 Microsoft Edge（Playwright 使用其稳定版内核）或 Chromium。

```powershell
cd web
npm install
npm run serve            # http://127.0.0.1:4173
npm test                 # 真实浏览器端到端测试（Playwright + Edge）
```

如使用全新 Linux 环境，可运行 `npx playwright install chromium` 并将 `playwright.config.mjs` 的 `channel` 改为 `'chromium'` 或删去。目录结构：

```text
web/
├─ public/                # 可静态部署的完整站点根目录
│  ├─ index.html
│  ├─ assets/             # CSS / JS / 本地音效 / 图标 / UTIF / 年表
│  └─ demo/               # 公开许可示例图、缩略图、credits.json、CREDITS.md
├─ scripts/               # 本地静态服务器、测试素材生成、部署辅助
├─ tests/                 # Playwright 端到端测试与合成测试素材
├─ playwright.config.mjs
└─ package.json
```

`scripts/make-fixtures.py` 用 Pillow 生成测试专用的抽象渐变色卡与损坏文件，全部标注 `SYNTHETIC TEST IMAGE / NOT MEDICAL`，与真实病理图库无关，也不会进入发布分支。

## 发布

站点发布在 `gh-pages` 分支，内容只有 `web/public/` 中的静态站点文件（含 `.nojekyll`）。GitHub Pages 源设置为 `gh-pages` 分支根目录。部署辅助脚本会把 `web/public/` 复制到一个干净的发布目录并创建/更新 `gh-pages` 分支，不包含测试、依赖、脚本或任何 `models/` / `data/` 私有资料。

```powershell
cd web
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-pages.ps1
# 若本机 Git 配置了失效代理，可仅对本次发布绕过：在末尾追加 -Direct
```

公开链接：<https://floatingfur.github.io/PathoNova/>。根 README 与 GitHub 仓库 Homepage 均可指向该地址。

## 参考与许可

- 网页实现参考了本仓库中 GPLv3 的 `src/free_pages.py`、`src/study_app.py`、`src/star_home.py`、`src/galaxy_motion.py`、`src/star_audio.py` 与 `tools/test_free.py` 的公开免费版行为；星图与界面由 HTML / CSS / Canvas 2D 重新实现，不依赖 Qt / OpenGL。
- 音效来自仓库公开的 `assets/sounds/*.wav`；医学年表来自公开的 `assets/history.json`；应用图标来自公开的 `assets/app_icon.png`。
- TIFF 解码：UTIF.js，MIT，许可全文在 `public/assets/vendor/UTIF-LICENSE.txt`。
- 示例图片：逐张署名、许可链接与来源列在 `public/demo/CREDITS.md` 和 `public/demo/credits.json`；均允许再分发。
- 本项目网页演示与主项目一致，按 GNU GPL v3.0 提供，不附带任何担保；仅供病理学课程复习，不能用于临床诊断。
