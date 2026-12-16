"""Resolution independent night skies for the desktop app. No network or fonts required."""

from PyQt5.QtCore import Qt,QPointF,QRectF
from PyQt5.QtGui import (QPixmap,QColor,QPainter,QLinearGradient,QRadialGradient,
    QPainterPath,QPen)


def grad(colors,y):
    g=QLinearGradient(0,0,0,y)
    for f,c in colors:g.setColorAt(f,QColor(c))
    return g
def halo(p,x,y,r,c,a):
    g=QRadialGradient(x,y,r)
    rgb=QColor(c)
    for f,opacity in ((0,1),(.3,.51),(.6,.16),(1,0)):
        rgb.setAlpha(int(a*opacity));g.setColorAt(f,rgb)
    p.setPen(Qt.NoPen);p.setBrush(g);p.drawEllipse(QPointF(x,y),r,r)
def glint(p,x,y,r,c):
    q=QPainterPath(QPointF(x,y-r))
    q.quadTo(x+r*.10,y-r*.12,x+.79*r,y)
    q.quadTo(x+.10*r,y+.11*r,x,y+r)
    q.quadTo(x-.10*r,y+.11*r,x-.79*r,y)
    q.quadTo(x-.10*r,y-.11*r,x,y-r)
    p.fillPath(q,QColor(c))
def star_icon(size=44):
    pix=QPixmap(size*2,size*2);pix.fill(Qt.transparent);pix.setDevicePixelRatio(2)
    p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing);p.scale(size/48,size/48)
    p.setBrush(grad([(0,'#8ba8ff'),(1,'#5051c4')],48))
    p.setPen(Qt.NoPen);p.drawRoundedRect(QRectF(1,1,46,46),14,14)
    p.setPen(QPen(QColor(235,240,255,200),1.35));p.setBrush(Qt.NoBrush)
    p.translate(24,24);p.rotate(-34);p.drawEllipse(QPointF(0,0),20,7.6);p.rotate(34)
    glint(p,-1,0,17,'#fffcdd');glint(p,11,-12,4.2,'#fff5ba')
    p.end()
    return pix
