# -*- mode: python ; coding: utf-8 -*-
"""Allowlist static interface resources. No course data or inference engine."""
from pathlib import Path
from runpy import run_path

root = Path(SPECPATH).parent
src = root / 'src'
assets = root / 'assets'
names = ['star%d' % n for n in range(7)] + ['home', 'open', 'tap', 'tab']
data = [(str(assets / 'history.json'), 'assets')]
data.extend((str(assets / 'sounds' / (name + '.wav')), 'assets/sounds') for name in names)
version_info = run_path(str(root / 'tools/windows_version.py'))['windows_version'](True)
a = Analysis(
    [str(src / 'start_free.py')], pathex=[str(src)], binaries=[], datas=data,
    hiddenimports=['PyQt5._QOpenGLFunctions_2_1', 'PyQt5.QtMultimedia', 'free_pages'],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['torch', 'torchvision', 'timm', 'transformers', 'scipy', 'sklearn',
              'matplotlib', 'pandas', 'tkinter', 'IPython', 'PyQt6', 'PySide2', 'PySide6',
              'study_engine', 'onnxruntime', 'cv2', 'openslide', 'openslide_bin'],
    noarchive=False)
pyz = PYZ(a.pure, a.zipped_data, cipher=None)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='PathoNova', version=version_info,
          debug=False, strip=False, upx=False, console=False,
          icon=str(assets / 'star.ico'))
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas,
               strip=False, upx=False, name='PathoNova-Free')
