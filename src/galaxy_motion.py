"""Medical timeline, planetary paths and the expanding star-core transition."""
import math,random
from PyQt5.QtCore import (QPointF,QRectF,Qt,QVariantAnimation,QEasingCurve)
from PyQt5.QtWidgets import QWidget
from PyQt5.QtGui import (QPen,QPainter,QPainterPath,QFont,QColor,QPixmap,
    QRadialGradient,QLinearGradient,QTransform)
from study_vision import ROOT,load
from star_art import halo,glint

def ink(p,x,y,text,size,color,bold=False,center=True,serif=False):
    f=QFont('SimSun' if serif else 'Microsoft YaHei UI')
    f.setPixelSize(size);f.setBold(bold)
    if serif:f.setLetterSpacing(QFont.AbsoluteSpacing,3)
    p.setFont(f)
    if center:x-=p.fontMetrics().horizontalAdvance(text)*.5
    p.setPen(QColor(0,3,14,234));p.drawText(QPointF(x+1,y+1.2),text)
    p.setPen(QColor(color));p.drawText(QPointF(x,y),text)
def ease(t):
    t=max(0.,min(t,1.));return t*t*(3.-2.*t)
def curve(a,b,c,d,t):
    k=1-t
    return a*(k**3)+b*(3*k*k*t)+c*(3*k*t*t)+d*(t**3)

class Chronicle:
    def __init__(self):
        self.facts=load(ROOT/'assets/history.json')
        self.core=QPointF()
        self.cache=None

    def ticker(self,t):
        return self.facts[int(t/6.)%len(self.facts)]

    def distant(self,p,w,h,t):
        # All visible scenery is computed locally. Cache only the distant dust.
        if not self.cache or self.cache.width()!=w or self.cache.height()!=h:
            self.cache=QPixmap(w,h);self.cache.fill(QColor('#020412'))
            a=QPainter(self.cache)
            halo(a,w*.45,h*.31,w*.54,'#192e63',112)
            halo(a,w*.89,h*.72,w*.39,'#2b2457',106)
            halo(a,w*.14,h*.72,w*.44,'#1c2040',88)
            r=random.Random(352)
            for i in range(520):
                u=r.uniform(-.2,1.2);x=u*w
                y=h*(.83-.96*u+.15*math.sin(u*4.3)+r.gauss(0,.092))
                color=r.choice(['#4976bd','#8d76c4','#4f639f','#8c5fb5','#628beb','#617db0'])
                halo(a,x,y,r.uniform(.024,.22)*h,color,r.randint(2,13))
            for i in range(3800):
                u=r.uniform(-.15,1.15)
                x=u*w
                y=h*(.83-.96*u+.15*math.sin(u*4.3)+r.gauss(0,.079))
                a.setPen(QColor(213,220,255,r.randrange(11,81)))
                a.drawPoint(QPointF(x,y))
            a.end()
        p.drawPixmap(0,0,self.cache)

    def orbits(self,p,w,h,t,positions):
        if len(positions)<7:return
        p.setRenderHint(QPainter.Antialiasing)
        center=positions[2]
        x,y=center.x(),center.y()
        halo(p,x,y,h*.48,'#53468c',89)
        for j,ang in enumerate((-14.,17.)):
            p.save();p.translate(center);p.rotate(ang)
            p.setBrush(Qt.NoBrush)
            a=w*(.377+.032*j);b=h*(.235+.020*j)
            for k in range(2):
                p.setPen(QPen(QColor(175,198,255,39 if k==0 else 15),.8))
                p.drawEllipse(QPointF(),a+k*8,b+k*4)
            for i in range(6):
                f=t*(.041+j*.019)+i*1.047+j*2.07
                sx=math.cos(f)*a;sy=math.sin(f)*b
                halo(p,sx,sy,10,'#afd1ff',109)
                glint(p,sx,sy,3.9,'#f6edf8')
            p.restore()
        p.setBrush(Qt.NoBrush)
        # Each satellite has a thin elliptical approach to its own orbit.
        for i,pt in enumerate(positions):
            if i==2:continue
            radius=60*min(w/1340,h/832)*(1.27 if i<2 else .92)
            p.save();p.translate(pt);p.rotate(11 if i%2 else -28)
            p.setPen(QPen(QColor(211,218,251,75),.9))
            p.drawArc(QRectF(-radius*1.35,-radius*.75,radius*2.7,radius*1.5),int(t*5*16+i*60*16),16*139)
            p.restore()
    def course(self,start,u):
        end=self.core
        delta=start-end
        tangent=QPointF(-delta.y(),delta.x())
        b=start+tangent*.52
        c=end+tangent*.44
        return curve(start,b,c,end,ease(u))
    def transfer(self,p,start,color,title,u):
        end=self.core
        tint=QColor(color)
        if u<1.04 and (start-end).manhattanLength()>25:
            center=self.course(start,u)
            p.save()
            for j in range(112):
                a=j/112
                k=max(0.,u-.43*a)
                if k<=0:continue
                q=self.course(start,k)
                phase=a*41+u*3.4
                d=math.sin(a*math.pi)*23*(1-.6*ease(u))
                q+=QPointF(d*math.cos(phase),d*math.sin(phase))
                tint.setAlpha(int(235*(1.-a)))
                p.setPen(Qt.NoPen);p.setBrush(tint)
                r=2.6-a*1.8
                p.drawEllipse(q,r,r)
            p.setOpacity(1-ease((u-.74)/.28))
            # Keep a single readable label attached to the moving body.
            ink(p,center.x(),max(28.,center.y()-47),title,20,'#fffae5',True)
            halo(p,center.x(),center.y(),56,color,221);glint(p,center.x(),center.y(),20,'#fffcee')
            p.restore()
        if u>.85:
            k=ease((u-.85)/.34);x,y=end.x(),end.y()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(237,232,255,int((1.-k)*238)),1.6))
            p.drawEllipse(end,19+k*134,19+k*134)
            halo(p,x,y,72+k*155,'#e0d5ff',int(k*186))
            if u>=1.03:ink(p,x,y-64,title,20,'#fff5dc',True)

class PageReveal(QWidget):
    """Open the actual destination view from the collected starlight."""
    def __init__(self,window,sky,page,origin):
        super().__init__(window)
        self.setGeometry(window.rect())
        self.sky=sky;self.page=page;self.center=origin;self.u=0.
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.anim=QVariantAnimation(self)
        self.anim.setDuration(310);self.anim.setStartValue(0.);self.anim.setEndValue(1.)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self.change)
        self.anim.finished.connect(self.done)
        self.show();self.raise_();self.anim.start()
    def change(self,x):
        self.u=x;self.update()
    def done(self):
        self.hide();self.parent().reveal=None;self.deleteLater()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(self.rect(),self.sky)
        x,y=self.center.x(),self.center.y()
        halo(p,x,y,self.width()*(.17+.84*self.u),'#eceeff',int(201*(1.-self.u)))
        s=self.u
        p.save();p.translate(x,y)
        matrix=QTransform();matrix.rotate((1.-s)*-23.,Qt.YAxis)
        matrix.scale(.026+.974*s,.018+.982*s**1.35)
        p.setTransform(matrix,True);p.translate(-x,-y)
        p.setOpacity(min(1.,s*6))
        p.drawPixmap(self.rect(),self.page)
        p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor('#fff6d8'),3*(1-s)))
        p.drawRoundedRect(QRectF(self.rect()),9,9)
        p.restore();p.end()
