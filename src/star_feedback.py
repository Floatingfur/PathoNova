"""Paint only during a tap or flight. The effect never receives input."""
import math

from PyQt5.QtCore import Qt, QPointF, QRectF, QVariantAnimation
from PyQt5.QtGui import QColor, QPainter, QPen, QCursor
from PyQt5.QtWidgets import QWidget, QPushButton, QListWidget

from star_art import glint, halo
from star_audio import SoundButton


def stardust(p, point, progress, radius, tint, sky=True):
    """Two fading wavefronts and a handful of curved, coasting sparks."""
    if not 0 <= progress < 1:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(point)
    fade = (1. - progress) ** 1.35
    distance = 1. - (1. - progress) ** 2.4
    edge = '#fff9e6' if sky else '#5957ca'
    halo(p, 0, 0, radius * (.29 + .47 * distance), tint, round(110 * fade))
    glint(p, 0, 0, radius * .22 * fade, edge)
    p.setBrush(Qt.NoBrush)
    for offset, color in [(0., tint), (.135, edge)]:
        u = (progress - offset) / (1. - offset)
        if u < 0:
            continue
        r = radius * (.095 + .88 * (1. - (1.-u) ** 2.2))
        pen = QColor(color)
        pen.setAlpha(round((1. - u) ** 1.55 * (226 if sky else 172)))
        p.setPen(QPen(pen, 1.65 - .88 * u))
        p.drawEllipse(QPointF(), r, r)
    for k in range(14 if sky else 8):
        phase = 2.4 * k + .47 * distance
        r = (.1 + distance * (.56 + .48 * ((k * 7) % 13) / 12.)) * radius
        x, y = math.cos(phase) * r, math.sin(phase) * r
        p.setOpacity(min(1., 1.48 * (1. - progress)))
        size = (1.6 + .83 * (k % 5)) * (.62 + .48 * math.sin(progress * math.pi))
        if sky:
            halo(p, x, y, 2.8 * size, tint, 129)
        glint(p, x, y, size, edge if k % 3 else tint)
    p.restore()


class TapRipple(QWidget):
    """One reusable transparent surface above the current page, including after a tab switch."""
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(100, 100)
        self.hide()
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(350)
        self.anim.setStartValue(0.)
        self.anim.setEndValue(1.)
        self.anim.valueChanged.connect(self.update_frame)
        self.anim.finished.connect(self.hide)
        for b in win.findChildren(QPushButton):
            if b is not win.start_button:
                b.pressed.connect(self.press)
        for w in win.findChildren(QListWidget):
            w.itemPressed.connect(self.press)

    def press(self, item=None):
        source = self.sender()
        if isinstance(source, QListWidget):
            rect = source.visualItemRect(item)
            source = source.viewport()
        else:
            rect = source.rect()
        dark = self.win.home.isVisible() or self.win.nav.isAncestorOf(source)
        if not isinstance(source, SoundButton) and source is not self.win.home.resume:
            cue = 'tab' if source.objectName() in ('tab', 'pair') else 'tap'
            self.win.sound.play(cue)
        if not self.win.home.scene.motion:
            return
        pos = source.mapFromGlobal(QCursor.pos())
        if not rect.contains(pos):
            pos = rect.center()
        point = source.mapTo(self.win, pos)
        self.anim.stop()
        self.move(point.x() - 50, point.y() - 50)
        self.dark = dark
        self.progress = 0.
        self.show()
        self.raise_()
        self.anim.start()

    def update_frame(self, value):
        self.progress = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        stardust(p, QPointF(50, 50), self.progress, 44,
                 '#ffdfaa' if self.dark else '#9284f4', self.dark)
        p.end()
