"""Windows Explorer product metadata shared by the two desktop editions."""
from pathlib import Path
from runpy import run_path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable,
    VarFileInfo, VarStruct, VSVersionInfo,
)


def windows_version(free):
    branding = run_path(str(Path(__file__).resolve().parents[1] / 'src' / 'branding.py'))
    name = branding['NAME']
    version = branding['VERSION']
    number = tuple(map(int, version.split('.'))) + (0,)
    strings = {
        'ProductName': name,
        'FileDescription': name + ' | ' + branding['CHINESE_NAME'] + (' 免费版' if free else ' 本地版'),
        'FileVersion': version,
        'ProductVersion': version,
        'InternalName': name,
        'OriginalFilename': name + '.exe',
    }
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=number, prodvers=number, mask=0x3f,
                          flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
        kids=[
            StringFileInfo([StringTable('080404B0', [StringStruct(k, v) for k, v in strings.items()])]),
            VarFileInfo([VarStruct('Translation', [0x0804, 1200])]),
        ],
    )
