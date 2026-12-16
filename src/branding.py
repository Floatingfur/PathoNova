"""Display names and first-run settings migration for both PathoNova editions."""
from pathlib import Path

NAME = 'PathoNova'
CHINESE_NAME = '星辰 · 病理读片室'
TAGLINE = '于微观之中，见万千星辰。'
VERSION = '2.2.1'


def import_settings(folder, free):
    """Preserve old settings without overwriting a preference or mixing editions."""
    if not folder:
        return
    dest = Path(folder)
    if dest.name != NAME + ('Free' if free else ''):
        return
    old = dest.with_name('SliceIdentifyFree' if free else 'SliceIdentify')
    for name in (('study.ini',) if free else ('study.ini', 'atlas_progress.json')):
        source = old / name
        target = dest / name
        try:
            if target.exists() or not source.is_file() or source.stat().st_size > 1048576:
                continue
            data = source.read_bytes()
            dest.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as out:
                out.write(data)
        except OSError:
            # Settings are optional, even on a read-only Windows profile.
            continue
