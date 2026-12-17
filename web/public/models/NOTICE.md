# PathoNova 2.2 网页识别模型：来源、改动与许可 / Model Notice

本目录是 **PathoNova 2.2 本地研究版** 中“病理切片识别（micro）+ 自动分型（router）”权重在浏览器本机运行的移植产物。网页演示免费、非商业、仅用于病理学课程复习与算法演示；**不是**医疗器械，分数是相似度排序分而非校准概率，不能用于临床诊断。模型推理只在访问者的浏览器内完成，用户选择的本地图片不会上传。

模型文件（`*.onnx`、`heads.bin`、`manifest.json`）只包含第三方预训练编码器权重与本项目本地训练的分类/检索头数值，不包含任何本地图谱图片或原始数据集。用于验证的本地图片保存在仓库外的工作目录，未进入 `web/public`。

## 1. 第三方模型与许可

| 组件 | 来源（固定 revision） | 许可 | 本地改动 |
| --- | --- | --- | --- |
| **Lunit ViT-Small/16 DINO（病理 SSL 预训练）** | <https://huggingface.co/1aurent/vit_small_patch16_224.lunit_dino>，revision `5932f87eea1ef29723e62bf279cc4345f3a81622`；原始许可 <https://raw.githubusercontent.com/lunit-io/benchmark-ssl-pathology/main/LICENSE>；论文 *Benchmarking Self-Supervised Learning on Diverse Pathology Datasets*（Lunit Inc.） | **Lunit, Inc. Public License for Benchmarking Self-supervised Learning on Diverse Pathology Datasets** —— **仅限非商业（Non-Commercial）**；不得用于任何商业用途或专利申请 | 由本地 `models/study/lunit.onnx`（86,814,800 字节，opset 16）动态量化为 `lunit.int8.onnx`（23,446,409 字节）；**未重新训练/微调** |
| **DINOv2-Small（Meta）** | <https://huggingface.co/facebook/dinov2-small>，revision `ed25f3a31f01632728cabb09d1542f84ab7b0056`；许可 <https://github.com/facebookresearch/dinov2/blob/main/LICENSE> | **Apache License 2.0** | 由本地 `models/study/dinov2.onnx`（86,777,822 字节，opset 16）动态量化为 `dinov2.int8.onnx`（23,476,320 字节）；**未重新训练/微调** |
| **ONNX Runtime Web**（`web/public/assets/vendor/ort/`） | <https://github.com/microsoft/onnxruntime>，npm `onnxruntime-web@1.31.1` | **MIT** | 仅复制 wasm-only 预编译 ESM/WASM 产物，未修改 |

许可全文见 `licenses/`：

- `licenses/lunit_LICENSE.txt` —— Lunit 公有许可全文（原始 `models/study/lunit_LICENSE`，未改动；含非商业、署名、无担保、责任限制等条款）。
- `licenses/dinov2_LICENSE.txt` —— Apache License 2.0 全文（原始 `models/study/dinov2_LICENSE`，未改动）。
- `licenses/onnxruntime-web_LICENSE.txt` —— MIT 许可全文（Copyright (c) Microsoft Corporation）。

> **Lunit 非商业限制（摘要，以许可原文为准）**：许可只授予为非商业目的复制、分享及制作 Adapted Material；不得将 Licensed Material 用于任何商业目的或与专利申请相关的用途；分享（含修改后的版本）必须保留署名、许可声明、免责声明与许可链接，并说明已作修改；不得附加限制他人行使许可权利的条款。本项目为免费、非商业的教学演示，不提供商业服务；如要商用，必须另行向 Lunit 取得许可或移除 Lunit 权重（同时注意 DINOv2 的 Apache-2.0 NOTICE 要求）。
>
> 我们**保留署名与许可链接**：Lunit Inc.（模型与许可）及上述 Hugging Face 转换仓；DinOv2 由 Meta Platforms, Inc. 以 Apache-2.0 发布。本次改动仅限格式转换、量化与浏览器端重实现，未声称获得 Lunit 的背书。

## 2. 本次转换与量化（已修改 Licensed Material，特此说明）

1. **编码器动态量化**：使用 `onnxruntime.quantization.quantize_dynamic`（onnxruntime 1.31.0 / onnx 1.23.2，opset 保留 16）：
   - 仅量化 `MatMul` 权重（`MatMulConstBOnly=True`）；权重 **INT8 per-channel（QInt8）**，激活由 `DynamicQuantizeLinear` 动态量化（QInt8），`MatMulInteger` 计算；其余算子（Conv、LayerNorm、Softmax、GELU 等）保持 FP32。
   - 量化后两个模型均 23.4 MB（原 86.8 MB），单文件 < 95 MB。
   - 未对模型结构做手工改写（量化工具自动重写子图）；未用任何外部数据或生图做校准/训练。
   - SHA-256：
     - `lunit.int8.onnx`：`2727e32d376b2c2d64e432bfe44081b8a5ad40feea65a5331c8698f48ce95e1d`
     - `dinov2.int8.onnx`：`5e428fd48cca3ebbe797c2162911623a533784e74a7580e12bb01d8d8c108d58`
2. **头文件压缩**：`work` 中本地 `models/study/micro.npz`、`router.npz` 的推理必需数组导出为 `heads.bin` + `manifest.json`：
   - `memory`（851×3072 / 1010×3072）、`coef`（转置为 类×3072）、`anchors` → **float16**（原 float32）；`center`、`gain` 保持 float32；`labels` int32；`ids`、`names`（来自本地 `book.json` 的中文病名）、`groups`、`mix` 在 `manifest.json` 中。
   - 精度核验：float16 化后 6 张测试图的 Top-5 排序与 FP32 头完全一致，首选分数误差 ≤ 0.0001。
3. **浏览器端实现**：`web/public/assets/js/engine.js` 用 ONNX Runtime Web CPU/WASM 重实现了原 `study_vision.views/pool/inputs`、`study_engine.combine/ranking` 与 `predict` 的切片推理路径、auto 路由、overview 组织裁剪加权与警告文案。使用 `onnxruntime-web@1.31.1` 的 wasm-only 构建（`ort.wasm.min.mjs` + `ort-wasm-simd-threaded.mjs` + `ort-wasm-simd-threaded.wasm`）。

**未包含**：`gross`（大体）head 所需的 DINOv2-base（343 MB）与 DINOv2-large（1.21 GB）双编码器，以及 `base.onnx`/`large.onnx`/`gross.npz`/`gross_lookup.npz`；浏览器版 `mode:'gross'` 或 auto 路由至 gross 时返回 `unsupported:true` 与说明性 note，不给出候选。`local_match`（atlas 像素近邻检索）也未移植，以免公开本地图谱的像素派生数据；返回 `match:null`。

## 3. 文件清单与大小（`web/public/models/`）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `lunit.int8.onnx` | 23,446,409 | Lunit ViT-Small 动态 INT8 per-channel，opset 16 |
| `dinov2.int8.onnx` | 23,476,320 | DINOv2-Small 动态 INT8 per-channel，opset 16 |
| `heads.bin` | 11,724,084 | micro + router 数组（float16/float32/int32 小端） |
| `manifest.json` | 8,400 | 数组偏移、ids/names/groups、输入预处理、编码器信息与 SHA-256 |
| `licenses/lunit_LICENSE.txt` | 13,510 | Lunit 许可全文 |
| `licenses/dinov2_LICENSE.txt` | 11,359 | Apache-2.0 全文 |
| `licenses/onnxruntime-web_LICENSE.txt` | 1,073 | MIT 许可全文 |
| `NOTICE.md` | 本文件 | 署名、改动与限制说明 |

（`models/` 合计约 58.68 MB，不含本说明。）

浏览器运行时 `web/public/assets/vendor/ort/`：

| 文件 | 字节 |
| --- | ---: |
| `ort.wasm.min.mjs` | 53,725 |
| `ort-wasm-simd-threaded.mjs` | 24,738 |
| `ort-wasm-simd-threaded.wasm` | 14,848,852 |

`web/public/assets/js/engine.js` 为新增的新 ES module（不依赖 CDN）。**合计新增约 73.6 MB**（models + ort + engine.js；最终值见 `work/model-scout/REPORT.md` 与 `models_inventory.json`）。

## 4. 浏览器端运行与隐私

- 依赖：同源加载 `manifest.json`、`heads.bin`、两个 `.onnx`、三个 ORT 文件；**无 CDN、无第三方请求**。CSP 需允许 `'wasm-unsafe-eval'`（WebAssembly 编译）与 `connect-src 'self'`；单线程 WASM **不需要** COOP/COEP 跨源隔离。
- 推理：默认 `ort.env.wasm.numThreads = 1`；可选 `threads` 但无跨源隔离时自动回退单线程。`ExecutionProviders: ['wasm']`，权重为 INT8 动态量化图。
- 图片输入解码：`File`/`Blob` 走 `createImageBitmap`（带 EXIF 方向），也接受 URL（同源或允许 CORS）。**不会**把图片字节通过 `fetch`/XHR 发往任何服务器。
- 缓存：模型随站点静态文件由浏览器 HTTP 缓存复用；不写 IndexedDB / Cache Storage / localStorage，不保存用户图片或识别结果。
- 更多性能、验证与接入说明见仓库中的 [`web/MODEL_VERIFICATION.md`](../../MODEL_VERIFICATION.md)。（该报告来自开发工作目录的验证记录；原始工作目录不随网页发布。）

## 5. 免责声明与引用

本项目不对模型或权重的完整性、准确性作任何担保（AS IS）。候选结果仅用于学习参考。引用时请保留：

- Lunit, Inc. — *Benchmarking Self-Supervised Learning on Diverse Pathology Datasets* 预训练模型（Lunit Public License, Non-Commercial），<https://huggingface.co/1aurent/vit_small_patch16_224.lunit_dino>。
- Meta AI — *DINOv2: Learning Robust Visual Features without Supervision*，DINOv2-Small（Apache-2.0），<https://huggingface.co/facebook/dinov2-small>。
- Microsoft — ONNX Runtime / ONNX Runtime Web 1.31.1（MIT），<https://github.com/microsoft/onnxruntime>。
