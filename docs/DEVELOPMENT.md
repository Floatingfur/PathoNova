# PathoNova 开发与构建

## 运行免费版

Windows x64 的已测环境是 Python 3.8.20、Qt 5.15.2、PyQt5 5.15.9。以下命令在仓库根目录的 PowerShell 中运行。图片浏览无需注册、模型或课程数据。

~~~powershell
py -3.8 -m venv .venv_app
& .venv_app/Scripts/python.exe -m pip install -r requirements-build.txt
& .venv_app/Scripts/python.exe tools/test_free.py
& .venv_app/Scripts/python.exe src/start_free.py
~~~

`src/start_free.py` 强制使用免费模式，即使本机同时有研究版资料也不会读取。相册与看图台位于 `src/free_pages.py`。测试只用临时生成的纯色图，检查七个入口、筛选、自测、双图对照、清空列表以及对原文件的保护。

`src/starfield.py` 和 `src/spiral_gl.py` 负责星空绘制。遇到 OpenGL 兼容性问题，可在启动前执行 `$env:SLICE_SOFTWARE_SKY='1'` 使用 Qt 软件绘制。音效和图标已随源码提供，修改设计后可运行以下生成脚本。

~~~powershell
& .venv_app/Scripts/python.exe tools/render_star_sounds.py
& .venv_app/Scripts/python.exe tools/star_icon.py
~~~

## 打包免费版

应用名称、中文名、宣传语和版本号在 `src/branding.py` 定义。免费版和本地版都使用 `PathoNova.exe`，两个版本的设置各自保存。首次启动只从对应旧版复制尚不存在的偏好文件。静音启动测试不会迁移设置。

~~~powershell
& .venv_app/Scripts/python.exe tools/build_free.py
Get-FileHash -Algorithm SHA256 dist/PathoNova-v2.2.1-win-x64.zip
~~~

构建会重建 `dist/PathoNova-Free`，请不要在该目录里保存自己的图片。脚本按 `build/free.spec` 打包、收集第三方声明并检查文件和内嵌模块，然后在临时目录解压并测试成品。构建工具可能从上游获取带 SHA-256 校验的许可文本。离线重打包时需先备齐这些声明。发布时只选择已经验证的免费版 ZIP 与 `dist/SHA256SUMS.txt`，不要打包整个 dist。

## 研究版代码

| 路径 | 用途 |
| --- | --- |
| `src/start_study.py` | 本地图谱入口。缺少图谱和知识卡时回到免费模式 |
| `src/study_engine.py`、`src/study_vision.py` | 本地 ONNX 推理、切片视野采样和图文候选排序 |
| `src/gross_lookup.py`、`src/gross_v21.py` | 同图检索、大体标本特征融合 |
| `src/encode_study.py`、`src/train_study.py` | 特征提取、分类头训练和离线评测 |
| `src/encode_gross.py`、`src/train_gross.py`、`src/refit_gross.py` | 大体标本分支的训练和复拟合 |
| `tools/fetch_*.py`、`tools/get_*.py` | 单独执行的数据及模型获取工具，使用前需核对来源与授权 |
| `tools/build_study.py`、`build/study.spec` | 只用于本机的完整构建，产物包含私有资源，不能用作本项目公开 Release |
| `src/gui/`、`src/launcher.py`、`build/legacy.spec` | 旧版研究代码，独立于当前免费版 |

本地推理的额外依赖见 `requirements-study.txt`。训练使用独立环境，`requirements-train.txt` 列出主要依赖，CUDA 和 PyTorch 需与设备匹配。只有重新检测图片文字时才需要 RapidOCR。训练、评测和私有打包脚本需要自备授权材料，不能仅靠仓库复现既有模型。

- 私有图谱位于 `models/study`，包括 atlas.json、book.json、atlas/ 和相关索引。识别需要相匹配的 ONNX 编码器及 NPZ 分类头。只使用自己验证过的文件。
- 人工复核资料保存在本机 `data/private_rules/`。其中 exam.json 记录 PDF 校验值、页码、标注框和排除项，photos.json 记录照片复核和裁剪规则，taxonomy.json 保存旧版类别卡与教学编号。变更原始文件后要重新复核。
- 旧版特定来源的分组和目录匹配可在本机 `work/v1_local_rules.json` 设置 exclude、folder_hints 和 split_exclusion。请使用匿名分组号。
- 大体训练需要基线分组、报告、预测和特征缓存。数据划分、图像、教材和训练结果均未随源码提供。

请勿把图片、个人标识、路径清单、模型、运行记录或课程资料放入提交或问题报告。
