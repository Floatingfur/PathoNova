"""Short, local UI sounds. See tools/render_star_sounds.py for the score."""
from pathlib import Path

from PyQt5.QtCore import (QObject, QPointF, QRectF, QSettings, QSize,
                          QStandardPaths, Qt, QUrl, pyqtSignal)
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt5.QtWidgets import QPushButton
from study_vision import ROOT

try:
    from PyQt5.QtMultimedia import QAudioDeviceInfo, QSoundEffect
except ImportError:  # Reading and navigation also work without Qt audio.
    QSoundEffect = None


class SoundBank(QObject):
    changed = pyqtSignal(bool)
    triggered = pyqtSignal(str)
    names = ['star%d' % i for i in range(7)] + ['open', 'home', 'tap', 'tab']

    def __init__(self, parent, persist=True):
        super().__init__(parent)
        self.settings = None
        path = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
        if persist and path:
            self.settings = QSettings(str(Path(path) / 'study.ini'), QSettings.IniFormat)
        self.enabled = (self.settings.value('sound', True, type=bool)
                        if self.settings is not None else True)
        self.effects = {}
        if QSoundEffect is None or QAudioDeviceInfo.defaultOutputDevice().isNull():
            return
        for name in self.names:
            path = ROOT / 'assets' / 'sounds' / (name + '.wav')
            if not path.is_file():
                continue
            effect = QSoundEffect(self)
            # Hidden test/preview windows exercise the playback path silently.
            if not persist:
                effect.setMuted(True)
                effect.setVolume(0.)
            effect.setSource(QUrl.fromLocalFile(str(path)))
            self.effects[name] = effect

    def ready(self):
        return [k for k, fx in self.effects.items() if fx.status() == QSoundEffect.Ready]

    def play(self, name):
        if not self.enabled:
            return
        fx = self.effects.get(name)
        if fx is not None and fx.status() != QSoundEffect.Error:
            # Do not restart a ringing voice during a burst of rapid clicks.
            if fx.isPlaying():
                return
            fx.play()
        self.triggered.emit(name)

    def stop(self):
        for fx in self.effects.values():
            if fx.isPlaying():
                fx.stop()

    def toggle(self):
        self.enabled = not self.enabled
        if self.settings is not None:
            self.settings.setValue('sound', self.enabled)
            self.settings.sync()
        self.changed.emit(self.enabled)
        if self.enabled:
            self.play('tab')
        else:
            self.stop()


def speaker(enabled):
    pix = QPixmap(40, 40)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor('#ffdfaa' if enabled else '#b3c0de')
    p.setPen(QPen(c, 1.45, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                             [(2, 8), (5, 8), (9, 4.5), (9, 15.5), (5, 12), (2, 12)]]))
    if enabled:
        for radius in (4, 7.4):
            p.drawArc(QRectF(10-radius, 10-radius, radius*2, radius*2), -42*16, 84*16)
    else:
        p.drawLine(13, 8, 17, 12)
        p.drawLine(13, 12, 17, 8)
    p.end()
    return QIcon(pix)


class SoundButton(QPushButton):
    def __init__(self, bank, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setIconSize(QSize(20, 20))
        self.setFixedSize(105, 36)
        self.setStyleSheet("""
            QPushButton {color:#e1edff; background:rgba(6,18,46,110);
                         border:1px solid rgba(186,207,254,85); border-radius:17px;
                         padding:0; font-size:13px;}
            QPushButton:hover,QPushButton:focus {background:rgba(75,95,164,145);color:white;}
            QPushButton:pressed {background:#3f5588;}
        """)
        bank.changed.connect(self.refresh)
        self.clicked.connect(bank.toggle)
        self.refresh(bank.enabled)
        if not bank.effects:
            self.setToolTip('当前没有可用音频输出，仍可正常复习')

    def refresh(self, enabled):
        self.setIcon(speaker(enabled))
        self.setText(' 音效开' if enabled else ' 音效关')
        self.setAccessibleName('关闭音效' if enabled else '开启音效')
        self.setToolTip(self.accessibleName() + '  ·  Ctrl+M')
