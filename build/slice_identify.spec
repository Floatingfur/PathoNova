# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（onedir 模式）。

用法（在项目根目录）:
  .venv_app\\Scripts\\pyinstaller.exe --noconfirm --clean build\\slice_identify.spec

产物: dist/SliceIdentify/SliceIdentify.exe + models/final/...
模型文件随包分发，exe 启动后通过 sys._MEIPASS 定位 models/final。
"""
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
SRC = os.path.join(ROOT, "src")
ASSETS = os.path.join(ROOT, "assets")
MODEL = os.path.join(ROOT, "models", "final")

datas = []
if os.path.isdir(MODEL):
    datas.append((MODEL, "models/final"))
# 类别知识卡与数据集统计随包分发（GUI 图鉴/关于页读取）
for f in ("taxonomy.json", "dataset_stats.json"):
    p = os.path.join(ROOT, "data", "manifests", f)
    if os.path.exists(p):
        datas.append((p, "data/manifests"))
for f in ("app_icon.png", "app_icon.ico"):
    p = os.path.join(ASSETS, f)
    if os.path.exists(p):
        datas.append((p, "assets"))

a = Analysis(
    [os.path.join(SRC, "launcher.py")],
    pathex=[SRC, ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "inference", "common",
        "onnxruntime", "onnxruntime.capi", "onnxruntime.capi.onnxruntime_pybind11_state",
        "gui", "gui.app", "gui.theme", "gui.widgets", "gui.pages", "gui.worker",
        # numpy.random 在 Cython 里动态 import 的 stdlib 模块，静态分析抓不到
        "secrets", "uuid", "hmac", "base64", "random", "hashlib", "binascii",
        "email", "http", "xml",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch", "torchvision", "transformers", "tokenizers", "safetensors",
        "scipy", "matplotlib", "pandas", "sklearn", "cv2", "IPython", "jupyter",
        "notebook", "sqlite3", "pydoc_data", "test", "unittest", "tkinter",
        "PyQt6", "PySide6", "PySide2", "pyqtgraph", "tensorboard",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SliceIdentify",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=True,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ASSETS, "app_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SliceIdentify",
)
