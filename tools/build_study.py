"""Create a separate private study edition without touching the v1 release."""
from pathlib import Path
import sys,subprocess,shutil
root=Path(__file__).resolve().parents[1]
dest=root/'dist/PathoNova 2.2.1'
if '--data-only' not in sys.argv:
    subprocess.run([sys.executable,str(root/'tools/render_star_sounds.py')],cwd=root,check=True)
    subprocess.run([sys.executable,str(root/'tools/star_icon.py')],cwd=root,check=True)
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--workpath',str(root/'work/packaging'),
                    str(root/'build/study.spec')],cwd=root,check=True)
    # The lone bootstrap exe under work is not a runnable build.
    tmp=root/'work/packaging/study/PathoNova.exe'
    if tmp.is_file():tmp.unlink()
if not (dest/'PathoNova.exe').is_file():raise RuntimeError('请先构建完整程序')
shutil.copytree(root/'models/study',dest/'models/study',dirs_exist_ok=True)
for name in ['复习版使用说明.md','数据与评测.md','考前默写要点.md']:
    if (root/'docs'/name).exists():shutil.copy2(root/'docs'/name,dest/name)
print(dest/'PathoNova.exe')
