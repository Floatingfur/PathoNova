"""Collect notices for the Windows study edition with the build interpreter.

Usage: python tools/collect_notices.py RELEASE_DIRECTORY [--offline]

The core inventory is available before packaging. After a one-directory build,
the PYZ table and native filenames also identify optional runtime components.
No source package is executed. Only missing upstream runtime notices with a
known digest may be downloaded, and only when the associated DLLs are present.
"""
import argparse
import hashlib
from importlib import metadata
from pathlib import Path
import platform
import re
import ssl
import sys


PACKAGES = ('PyQt5-Qt5', 'PyQt5', 'PyQt5-sip', 'numpy', 'Pillow', 'PyInstaller')
OPTIONAL = {
    'packaging': 'packaging', 'pkg_resources': 'setuptools',
    'setuptools': 'setuptools', 'pyreadline3': 'pyreadline3',
    'zipp': 'zipp', 'importlib_metadata': 'importlib-metadata',
    'altgraph': 'altgraph', 'pefile': 'pefile', 'win32ctypes': 'pywin32-ctypes',
}
NOTICE = re.compile(r'^(?:licen[cs]e|copying|notice|copyright|third[-_ ]?party(?:[-_ ]notices?)?)(?:$|[._-])', re.I)
SUPPLEMENTS = {
    ('Python', '3.8.20'): (
        'python/cpython/v3.8.20/Doc/license.rst',
        '4f2940a0573da613e787683a2fe6980a9c169a37c366b9b6316ae79ec3846d87'),
    ('OpenSSL', '3.5.7'): (
        'openssl/openssl/openssl-3.5.7/LICENSE.txt',
        '7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a'),
}


def bundle_modules(folder):
    """Read the Python archive table without importing anything from the target."""
    modules = set()
    for exe in sorted(folder.glob('*.exe')):
        from PyInstaller.archive.readers import CArchiveReader
        try:
            archive = CArchiveReader(str(exe))
            for part in archive.toc:
                if part.lower().endswith('.pyz'):
                    pyz = archive.open_embedded_archive(part)
                    modules.update(n.split('.')[0] for n in pyz.toc)
        except (OSError, ValueError, RuntimeError) as exc:
            print('Could not inspect', exe.name, type(exc).__name__, file=sys.stderr)
    return modules


def installed_notices(dist):
    """Follow only files recorded for this distribution, even in shared PyQt5/."""
    root = Path(dist.locate_file('')).resolve()
    result = {}
    for rel in sorted(dist.files or (), key=str):
        if not NOTICE.match(rel.name) or '..' in rel.parts:
            continue
        source = Path(dist.locate_file(rel)).resolve()
        source.relative_to(root)  # disallow external files reached through links
        if not source.is_file() or source.suffix.lower() in {'.py', '.pyc', '.pyd', '.dll'}:
            continue
        parts = rel.parts
        if parts[0].endswith(('.dist-info', '.egg-info')):
            parts = parts[1:]
        elif parts[0].casefold()==dist.metadata['Name'].casefold():
            parts = parts[1:]
        if len(parts)>1 and parts[0].lower() == 'licenses':
            parts = parts[1:]
        blob = source.read_bytes()
        if blob and blob not in result.values():
            result[Path(*parts).as_posix()] = blob
    return result


def pyqt_notice(qt, dist):
    """PyQt5 5.15.9's Windows wheel lacks LICENSE. Qt ships the full GPL text."""
    text = next(b for b in qt.values() if b'GNU LESSER GENERAL PUBLIC LICENSE' in b)
    start = text.index(b'GNU GENERAL PUBLIC LICENSE')
    end = text.index(b'GNU LESSER GENERAL PUBLIC LICENSE', start)
    gpl = text[start:end].strip()
    if b'Version 3, 29 June 2007' not in gpl or b'END OF TERMS AND CONDITIONS' not in gpl:
        raise RuntimeError('Check the installed GPLv3 license text')
    stub = Path(dist.locate_file('PyQt5/QtCore.pyi'))
    copyright_line = next(line.lstrip('# ').strip() for line in
                          stub.read_text(encoding='utf-8').splitlines()
                          if 'Copyright' in line and 'Riverbank' in line)
    return {'COPYING.GPL3': gpl+b'\n',
            'NOTICE.txt': (copyright_line+'\nPyQt5 '+dist.version+' (GPL v3)\n'
                           'https://www.riverbankcomputing.com/software/pyqt/\n').encode('utf-8')}


def supplement(name, version, out, offline):
    """Resolve missing CPython/native notices by hash, never arbitrary URLs."""
    source = SUPPLEMENTS.get((name,version))
    if source is None:
        return False
    relative, expected = source
    if out.is_file() and hashlib.sha256(out.read_bytes()).hexdigest()==expected:
        return True
    if offline:
        return False
    try:
        # Use pip's CA bundle on isolated Windows distributions.
        from pip._vendor import requests
        response = requests.get('https://raw.githubusercontent.com/'+relative, timeout=12)
        response.raise_for_status()
    except (ImportError, OSError) as exc:
        print('Missing upstream notice:', name, type(exc).__name__, file=sys.stderr)
        return False
    if hashlib.sha256(response.content).hexdigest()!=expected:
        raise ValueError('Unexpected upstream notice digest for '+name)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(response.content)
    return True


def collect(directory, offline=False):
    folder = Path(directory).resolve()
    dest = folder/'licenses'
    dest.mkdir(parents=True, exist_ok=True)
    modules = bundle_modules(folder)
    extras = sorted({name for mod,name in OPTIONAL.items() if mod in modules})
    binaries = {p.name.lower() for p in folder.rglob('*.dll')}
    entries = []

    def put(name, version, notices, source, notes=''):
        if not notices:
            raise RuntimeError('Missing license files for '+name)
        for filename, content in notices.items():
            target = dest/name/filename
            target.resolve().relative_to(dest.resolve())
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        entries.append((name, version, source, notes))

    ver = platform.python_version()
    bases = (Path(sys.base_prefix), Path(sys.prefix))
    files = {f.name:f.read_bytes() for d in bases for f in d.glob('*')
             if f.is_file() and re.fullmatch(r'licen[cs]e(?:_python)?(?:\.txt)?',f.name,re.I)}
    put('Python', ver, files, 'https://www.python.org/downloads/release/python-'+ver.replace('.','')+'/',
        'CPython 源码包。')
    qt = None
    for name in (*PACKAGES,*extras):
        dist = metadata.distribution(name)
        version = dist.version
        source = 'https://pypi.org/project/'+name+'/'+version+'/#files'
        files = installed_notices(dist)
        note = ''
        if name=='PyQt5-Qt5':
            qt = files
            source = ('https://download.qt.io/archive/qt/'+'.'.join(version.split('.')[:2])+
                      '/'+version+'/single/')
            note = 'Qt 共享库及插件。下载 qt-everywhere-src-'+version+' 源码包。'
        elif name=='PyQt5':
            if not files:
                files = pyqt_notice(qt, dist)
            note = 'Riverbank Computing 的 Qt Python 绑定。'
        elif name=='PyInstaller':
            note = '构建工具及程序引导器，许可例外见 COPYING.txt。'
        elif name=='numpy':
            note = '随附的 OpenBLAS、LAPACK 和 GCC 运行库声明见本目录 LICENSE.txt。'
        elif name=='Pillow':
            note = '图像编解码库及其版权声明见本目录 LICENSE。'
        put(name, version, files, source, note)
    for filename in sorted(binaries):
        match = re.search(r'libopenblas.*?v(\d+\.\d+\.\d+)',filename)
        if match:
            version = match.group(1)
            entries.append(('OpenBLAS',version,'https://github.com/OpenMathLib/OpenBLAS/tree/v'+version,
                            '随 NumPy 提供，许可见 numpy/LICENSE.txt。'))
            break
    if 'libffi-7.dll' in binaries or any(d.startswith('libcrypto-') for d in binaries):
        if not supplement('Python',ver,dest/'Python'/'third-party-licenses.rst',offline):
            print('Review CPython third-party notices for',ver,file=sys.stderr)
        entries.append(('CPython 第三方组件',ver,'https://github.com/python/cpython/blob/v'+ver+
                        '/Doc/license.rst','含 Windows 构建所用的 libffi 等组件声明。'))
    if any(d.startswith(('libssl-','libcrypto-')) for d in binaries):
        version = ssl.OPENSSL_VERSION.split()[1]
        url = 'https://github.com/openssl/openssl/tree/openssl-'+version
        if not supplement('OpenSSL',version,dest/'OpenSSL'/'LICENSE.txt',offline):
            print('Review OpenSSL license for',version,file=sys.stderr)
        entries.append(('OpenSSL',version,url,'随 Python 加载的加密和 TLS 库。'))

    lines = ['# 第三方组件与源码获取', '',
             '以下版本取自本次 Windows 构建环境。许可和版权声明保存在同名子目录中。', '',
             '在 PyPI 页面进入 Download files，选择 Source Distribution 下载源代码包。'
             '若链接指向源码仓库，请使用对应版本的标签。', '']
    for name, version, link, note in entries:
        lines.append('- ['+name+' '+version+']('+link+')'+('　'+note if note else ''))
    lines += ['', 'Qt 以共享库形式随程序提供。替换时请保留原有目录结构并使用兼容的库和插件。', '']
    (dest/'SOURCES.md').write_text('\n'.join(lines),encoding='utf-8-sig')
    return dest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path,help='Application release directory')
    parser.add_argument('--offline',action='store_true',help='Only collect local notices')
    args=parser.parse_args()
    print(collect(args.directory,args.offline))
