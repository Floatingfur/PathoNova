# PathoNova · 星辰 · 病理读片室

> 于微观之中，见万千星辰。

[**在线体验研究版网页演示**](https://floatingfur.github.io/PathoNova/) · [**下载 Windows 64 位免费版**](https://github.com/Floatingfur/PathoNova/releases/download/v2.2.1/PathoNova-v2.2.1-win-x64.zip) · [发布说明与校验文件](https://github.com/Floatingfur/PathoNova/releases/tag/v2.2.1) · [开发与构建](docs/DEVELOPMENT.md) · [GPLv3](LICENSE)

**不用下载，先试一试：** 打开 [PathoNova 2.2 研究版网页演示](https://floatingfur.github.io/PathoNova/)，按本地研究版还原星图七入口、大体 / 切片图谱与诊断依据、随机自测、图像识别、批量识别与数据评测。**切片识别在浏览器本机真实运行**（Lunit DINO + DINOv2 量化权重随站点加载），你选择、粘贴或拖入的图片只在本机解码与计算，不上传、不落盘。为遵守“本地数据不上传”，网页只内置公开许可示例图谱（11 张）与切片模型，不含 967 张本地课程图谱、约 1.5GB 大体识别双编码器及 SVS 读取；详细边界、验证与隐私设计见 [网页演示说明](web/README.md)。

[![PathoNova 2.2 研究版网页演示星图](docs/web-demo-home.png)](https://floatingfur.github.io/PathoNova/)

把自己的大体标本照片和病理切片分开整理，放大观察，也可以把两张图片并排对照。准备自测时，把病名写在文件名中，抽题后先看图回忆，再显示答案。

![PathoNova 病理读片室免费版星图，包含大体标本、病理切片、单图浏览、双图对照、使用指南和两种自测](docs/free-home.png)

## 第一次使用

1. 下载 Release 中的 `PathoNova-v2.2.1-win-x64.zip`，解压整个文件夹，双击 **PathoNova.exe**。无需登录或安装 Python。
2. 点击 **大体标本** 或 **病理切片**，拖入图片或选择文件夹。两个相册相互独立，按文件名筛选。导入文件夹会包含子目录。
3. 点击 **随机自测** 隐藏题名。回忆后点 **显示文件名**，切换下一张会再次隐藏。点击 **结束自测** 恢复搜索。

| 操作 | 用法 |
| --- | --- |
| 单图浏览 | 滚轮缩放，拖动平移，双击复位 |
| 双图对照 | 同时选择两张，或向左右栏分别拖图，两侧可独立缩放 |
| 返回星图 | 点击导航栏左侧按钮，或按 `Alt + Home` |
| 安静复习 | `Ctrl + M` 切换音效。星图右上角可暂停动画 |

免费版支持 JPEG、PNG、BMP、WebP、TIFF。多页图像仅读取首页。数字全切片请先导出普通图片。图片只在本机打开，退出后需重新添加。清空列表不会删除原文件。应用只记住音效开关。首次启动时会沿用上一版的静音偏好。

## 版本范围

**公开下载的免费版不含 AI 识别功能、训练数据、考试资料、教材卡片和模型权重。** 自测使用你提供的文件名，不会生成诊断。请只使用有权使用的图片。本项目仅供学习，不能用于临床诊断。

仓库另保留本地研究版的训练、评测、推理和打包代码。复现研究版需要另行准备有授权的图像、标注、数据划分和模型。公开版本不会自动获取这些资源。

## 从源码启动

在 Windows x64 上，使用 Python 3.8 和 PowerShell，在仓库根目录执行以下命令。

~~~powershell
py -3.8 -m venv .venv_app
& .venv_app/Scripts/python.exe -m pip install -r requirements.txt
& .venv_app/Scripts/python.exe src/start_free.py
~~~

[开发说明](docs/DEVELOPMENT.md) 包含离线测试、构建 Windows 压缩包和私有数据隔离方式。星图使用 Qt/OpenGL 绘制，音效由 [合成脚本](tools/render_star_sounds.py) 生成。

## 许可

项目源码与自制界面资源采用 [GNU GPL v3.0](LICENSE)。免费提供，不附带任何担保。第三方组件按各自许可证提供，Windows 包的 `licenses/SOURCES.md` 列有版本和源码获取方式。自备数据、模型及引用资料的权利归各自权利人所有。
