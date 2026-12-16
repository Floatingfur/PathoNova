"""Build only the data-free edition, audit the payload, then test a fresh extraction."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from collect_notices import collect, bundle_modules

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'dist' / 'PathoNova-Free'
ARCHIVE = ROOT / 'dist' / 'PathoNova-v2.2.1-win-x64.zip'


def check_payload():
    allowed = {'PathoNova.exe', 'base_library.zip', 'LICENSE', 'README.md', 'assets/history.json'}
    allowed.update('assets/sounds/' + s + '.wav' for s in
                   ['star%d' % i for i in range(7)] + ['tap', 'tab', 'home', 'open'])
    missing = {name for name in allowed if not (APP / name).is_file()}
    if missing:
        raise RuntimeError('Incomplete release: %s' % missing)
    blocked = {'study_engine', 'cv2', 'onnxruntime', 'torch', 'transformers', 'openslide'}
    modules = bundle_modules(APP)
    if not {'free_pages', 'study_app', 'star_home'} <= modules or modules & blocked:
        raise RuntimeError('Unexpected program modules')
    with ZipFile(APP / 'base_library.zip') as base:
        if any(not item.endswith('.pyc') for item in base.namelist()):
            raise RuntimeError('Unexpected Python standard library payload')
    paths = []
    for file in sorted(APP.rglob('*')):
        file.resolve().relative_to(APP.resolve())
        if file.is_symlink():
            raise RuntimeError('Unexpected link: %s' % file)
        if file.is_dir():
            continue
        rel = file.relative_to(APP)
        group = rel.parts[0]
        if rel.as_posix() in allowed:
            if group == 'assets' and file.read_bytes() != (ROOT / rel).read_bytes():
                raise RuntimeError('Interface resource changed: %s' % file)
        elif group == 'licenses' or group.startswith('pyreadline3-') and group.endswith('.dist-info'):
            file.read_text(encoding='utf-8-sig')
        elif len(rel.parts) == 1 or group in ('PIL', 'numpy', 'PyQt5'):
            if file.suffix.lower() not in {'.dll', '.pyd', '.qm'}:
                raise RuntimeError('Unexpected runtime file: %s' % file)
        else:
            raise RuntimeError('Unexpected release file: %s' % file)
        paths.append(file)
    return paths


def verify(zipfile):
    with tempfile.TemporaryDirectory() as tmp, ZipFile(zipfile) as z:
        if z.testzip():
            raise RuntimeError('Failed archive integrity check')
        z.extractall(tmp)
        folder = Path(tmp) / APP.name
        subprocess.run([str(folder / 'PathoNova.exe'), '--smoke', '--verify-ui'],
                       check=True, cwd=folder, timeout=100, creationflags=subprocess.CREATE_NO_WINDOW)
        report = json.loads((folder / 'ui_check.json').read_text(encoding='utf8'))
        print(report, flush=True)
        if not (report['title'].startswith('PathoNova') and report['version'] == '2.2.1' and
                report['free'] and report['home'] and report['mute_stopped'] and
                report['quiet_routes'] and report['pages'] == [0, 1, 2, 3, 4, 0, 1]):
            raise RuntimeError('Free edition navigation failed')
        if report['ready_sounds'] and (len(report['ready_sounds']) != 11 or not report['muted_playback']):
            raise RuntimeError('Free edition audio check failed')


def main():
    if '--package-only' not in sys.argv:
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm',
                        '--workpath', 'work/free_pack', 'build/free.spec'], cwd=ROOT, check=True)
    if not (APP / 'PathoNova.exe').is_file():
        raise RuntimeError('Build the free viewer before packaging')
    collect(APP, '--offline' in sys.argv)
    shutil.copyfile(ROOT / 'LICENSE', APP / 'LICENSE')
    shutil.copyfile(ROOT / 'docs/RELEASE.md', APP / 'README.md')
    payload = check_payload()
    with ZipFile(ARCHIVE, 'w', ZIP_DEFLATED, compresslevel=6) as z:
        for path in payload:
            z.write(path, path.relative_to(APP.parent).as_posix())
    verify(ARCHIVE)
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    print(ARCHIVE, len(payload), digest)
    ARCHIVE.with_name('SHA256SUMS.txt').write_text(digest + '  ' + ARCHIVE.name + '\n', encoding='ascii')


if __name__ == '__main__':
    main()
