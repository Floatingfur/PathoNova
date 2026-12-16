# -*- coding: utf-8 -*-
"""一键打包：PyInstaller(onordir) -> 中文命名 -> 附说明 -> 压缩。

用法:
  .venv_app\\Scripts\\python.exe tools\\build_exe.py
前置: models/final/model.onnx 已由 src/export_onnx.py 生成。
"""
import os
import sys
import shutil
import subprocess
import zipfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BUILD = os.path.join(ROOT, "build")
APP_NAME = "病理切片识别系统"
VER = "v1.1"

USAGE = """病理切片智能识别系统 {ver}
=====================================

一、启动
  双击「病理切片识别系统.exe」即可。首次启动约 3-8 秒（加载视觉模型）。
  请勿把 exe 单独拷走——models 文件夹必须与 exe 在同一目录。

二、单张识别
  1) 把显微镜拍摄的切片照片拖进左侧虚线框（或点击选择文件）；
  2) 右侧自动给出最可能的病变类别、Top-5 概率与镜下特征知识卡；
  3) 「生成热力图」会标出模型关注的区域，可用于复核；
  4) 「导出报告」生成一份 HTML 报告（含图片、概率、知识卡），可直接打印或存档。

三、批量识别
  选择图片或整个文件夹，点「开始识别」，完成后可「导出 CSV」。
  CSV 为 UTF-8-BOM 编码，Excel 打开中文不乱码。

四、类别图鉴
  26 个病变类别的代表图与镜下特征，支持搜索与按系统筛选。

五、准确性说明
  - 训练数据：615 张 H&E 教学切片照片、26 类、来自 15 位同学拍摄。
  - 指标：见「关于系统」页（Top-1 / Top-3 / 宏平均 F1）。
  - 置信度 < 0.45 时系统会提示人工复核；本软件仅用于病理教学与切片识别辅助，
    不能替代病理医师的临床诊断。

六、常见问题
  - 提示「模型未就绪」：确认 models\\final\\model.onnx 存在且完整；
  - 双击无反应：查看同目录 crash.log；
  - 识别很慢：关闭其他占用 CPU 的程序；批量识别会多线程占用 CPU。

七、目录说明
  病理切片识别系统.exe   主程序
  models\\final\\         模型（ONNX + 类别知识卡 + 元信息 + 代表图）
  使用说明.txt           本文件
"""


def run(cmd, cwd=None):
    print(">>>", " ".join(cmd) if isinstance(cmd, list) else cmd)
    p = subprocess.run(cmd, cwd=cwd or ROOT, shell=isinstance(cmd, str))
    if p.returncode != 0:
        raise SystemExit("命令失败，退出码 %d" % p.returncode)


def clean_workdir_trap():
    """删除 build 工作目录里的半成品 exe。

    PyInstaller 在 build/<spec 名>/ 下也会生成一个同名 exe，但它缺少
    python38.dll / _internal 等运行时文件，双击只会弹错误框。
    这是用户最容易误点的地方，构建完成后必须清掉。
    """
    work = os.path.join(BUILD, "slice_identify")
    removed = []
    for name in ("SliceIdentify.exe", "SliceIdentify.pkg", "SliceIdentify.exe.notanexecutable"):
        p = os.path.join(work, name)
        if os.path.exists(p):
            try:
                os.remove(p)
                removed.append(name)
            except OSError:
                pass
    with open(os.path.join(BUILD, "说明_这里没有可运行程序.txt"), "w", encoding="utf-8") as f:
        f.write(
            "本文件夹只存放 PyInstaller 的中间构建文件，不能双击运行。\n\n"
            "请运行以下位置的主程序：\n"
            "  ..\\dist\\病理切片识别系统\\病理切片识别系统.exe\n\n"
            "（build/ 下的 SliceIdentify.exe 是半成品，缺少 python38.dll 与 _internal，\n"
            "  双击只会报错；构建脚本 tools/build_exe.py 已自动清理它。）\n"
        )
    if removed:
        print("已清理中间产物: %s" % ", ".join(removed))


def main():
    model = os.path.join(ROOT, "models", "final", "model.onnx")
    if not os.path.exists(model):
        raise SystemExit("缺少 %s，请先运行 src/export_onnx.py" % model)
    pyinstaller = os.path.join(ROOT, ".venv_app", "Scripts", "pyinstaller.exe")
    if not os.path.exists(pyinstaller):
        raise SystemExit("缺少 %s" % pyinstaller)

    run([pyinstaller, "--noconfirm", "--clean",
         os.path.join(BUILD, "slice_identify.spec")], cwd=ROOT)

    src_dir = os.path.join(DIST, "SliceIdentify")
    if not os.path.isdir(src_dir):
        raise SystemExit("打包产物不存在: %s" % src_dir)
    final_dir = os.path.join(DIST, APP_NAME)
    if os.path.isdir(final_dir):
        shutil.rmtree(final_dir)
    os.rename(src_dir, final_dir)

    old_exe = os.path.join(final_dir, "SliceIdentify.exe")
    new_exe = os.path.join(final_dir, "%s.exe" % APP_NAME)
    if os.path.exists(old_exe):
        os.rename(old_exe, new_exe)

    with open(os.path.join(final_dir, "使用说明.txt"), "w", encoding="utf-8") as f:
        f.write(USAGE.format(ver=VER))

    # 大小统计
    total = 0
    for dp, _, fns in os.walk(final_dir):
        for fn in fns:
            total += os.path.getsize(os.path.join(dp, fn))
    print("打包目录: %s (%.1f MB)" % (final_dir, total / 1048576))

    # 压缩
    zpath = os.path.join(DIST, "%s_%s_win64.zip" % (APP_NAME, VER))
    if os.path.exists(zpath):
        os.remove(zpath)
    t0 = time.time()
    print("压缩中（模型文件较大，约需 1-3 分钟）...")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dp, _, fns in os.walk(final_dir):
            for fn in fns:
                fp = os.path.join(dp, fn)
                arc = os.path.join(APP_NAME, os.path.relpath(fp, final_dir))
                z.write(fp, arc)
    print("压缩完成 %.0fs -> %s (%.1f MB)" % (time.time() - t0, zpath,
                                            os.path.getsize(zpath) / 1048576))
    clean_workdir_trap()
    print("主程序: %s" % new_exe)


if __name__ == "__main__":
    main()
