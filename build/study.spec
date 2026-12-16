# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
root=Path(SPECPATH).parent
site=root/'.venv_app/Lib/site-packages'
src=root/'src'
data=[(str(root/'assets/history.json'),'assets'),(str(root/'assets/sounds/*.wav'),'assets/sounds')]
for p in site.glob('openslide*dist-info'):
    for name in ('licenses','LICENSE','COPYING','COPYING.LESSER'):
        if (p/name).exists():
            data.append((str(p/name),'licenses/'+p.name+('/'+name if (p/name).is_dir() else '')))
for p in site.glob('opencv*dist-info'):
    for note in p.glob('LICENSE*'):data.append((str(note),'licenses/'+p.name))
a=Analysis([str(src/'start_study.py')],pathex=[str(src)],
    binaries=[(str(site/'openslide_bin/libopenslide-1.dll'),'openslide_bin')],
    datas=data,
    hiddenimports=['PyQt5._QOpenGLFunctions_2_1','PyQt5.QtMultimedia','onnxruntime.capi.onnxruntime_pybind11_state','openslide_bin','openslide','secrets','uuid','hmac','hashlib','binascii','email','http','xml','random'],
    hookspath=[],hooksconfig={},runtime_hooks=[],
    excludes=['torch','torchvision','timm','transformers','scipy','sklearn','pandas','tkinter','IPython','matplotlib','PyQt6','PySide2','PySide6'],
    noarchive=False)
pyz=PYZ(a.pure,a.zipped_data,cipher=None)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='病理读片室',debug=False,
    strip=False,upx=False,console=False,disable_windowed_traceback=True,icon=str(root/'assets/star.ico'))
coll=COLLECT(exe,a.binaries,a.zipfiles,a.datas,strip=False,upx=False,name='病理读片室 2.2')
