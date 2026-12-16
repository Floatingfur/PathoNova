"""Exercise the free edition with temporary solid-color files and no private resources."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import study_app
from branding import NAME, VERSION, import_settings


def check_settings():
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        for free in (False, True):
            suffix = 'Free' if free else ''
            old = base / ('SliceIdentify' + suffix)
            new = base / (NAME + suffix)
            old.mkdir()
            setting = b'sound=false' if free else b'sound=true'
            (old / 'study.ini').write_bytes(setting)
            (old / 'atlas_progress.json').write_bytes(b'[3, 5]')
            import_settings(new, free)
            assert (new / 'study.ini').read_bytes() == setting
            assert (new / 'atlas_progress.json').exists() == (not free)
            if not free:
                assert (new / 'atlas_progress.json').read_bytes() == b'[3, 5]'
            (new / 'study.ini').write_bytes(b'new preferences')
            import_settings(new, free)
            assert (new / 'study.ini').read_bytes() == b'new preferences'
            assert (old / 'study.ini').read_bytes() == setting


def test():
    check_settings()
    app = QApplication([])
    app.setStyle('Fusion')
    app.setStyleSheet(study_app.CSS)
    with TemporaryDirectory() as tmp, patch.object(study_app, 'BUNDLE', Path(tmp) / 'missing'):
        window = study_app.Window(persist=False, free=True)
        window.setAttribute(Qt.WA_DontShowOnScreen)
        assert window.windowTitle().startswith(NAME) and VERSION in window.windowTitle()
        window.resize(1020, 650)
        window.show()
        QTest.qWait(180)
        assert window.stack.currentWidget() is window.home
        window.home.motion.click()
        for i, page in enumerate([0, 1, 2, 3, 4, 0, 1]):
            window.home.stars[i].click()
            assert window.stack.currentIndex() == page
            assert window.width() == 1020
            window.start_button.click()
        window.home.resume.click()
        assert window.stack.currentWidget() is window.single
        paths = []
        for name, color in [('蓝.png', 'blue'), ('金.jpg', 'gold'), ('绿.tif', 'green')]:
            paths.append(Path(tmp) / name)
            Image.new('RGB', (120, 80), color).save(paths[-1])
        window.single.add_paths(paths[:1])
        assert window.single.viewers[0].pic
        window.buttons[3].click()
        window.batch.add_paths(paths)
        assert all(v.pic for v in window.batch.viewers)
        window.batch.clear(1)
        assert window.batch.viewers[0].pic and not window.batch.viewers[1].pic
        for i, album in enumerate((window.gross, window.micro)):
            window.buttons[i].click()
            album.reset_filter()
            album.add_paths([Path(tmp)] + paths)
            assert len(album.paths) == 3
            album.search.setText('蓝')
            assert album.list.count() == 1
            album.random_test()
            assert album.blind and album.list.count() == 3
            assert all(p.name not in album.title.text() for p in paths)
            album.reveal.click()
            assert not album.blind and album.title.text() in {p.name for p in paths}
            album.next.click()
            assert album.blind
            album.clear_album()
            assert not album.paths and all(p.is_file() for p in paths)
        assert 'study_engine' not in sys.modules and 'onnxruntime' not in sys.modules
        window.close()
        app.processEvents()
    print('Free viewer OK')


if __name__ == '__main__':
    test()
