"""Local study dashboard with animated galaxy navigation."""
import json
from pathlib import Path
from PyQt5.QtCore import Qt,QPointF,QRectF,QSize,QStandardPaths
from PyQt5.QtGui import (QIcon,QPixmap,QPainter,QPen,QColor,QPainterPath,QLinearGradient,QFont)
from PyQt5.QtWidgets import QWidget,QPushButton,QAbstractButton
from branding import NAME, CHINESE_NAME, TAGLINE
from star_audio import SoundButton
from star_feedback import stardust
from star_art import glint,star_icon,halo
from starfield import context_info,GLField,SoftwareField
import math,time
from galaxy_motion import Chronicle,ink,ease,PageReveal

def glyph(k,accent='#5056b5',size=26):
    img=QPixmap(size*2,size*2);img.fill(Qt.transparent);img.setDevicePixelRatio(2)
    p=QPainter(img);p.setRenderHint(QPainter.Antialiasing);p.scale(size/32,size/32)
    p.setPen(QPen(QColor(accent),1.85,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin));p.setBrush(Qt.NoBrush)
    def line(*xy):p.drawLine(*xy)
    def box(x,y,w,h,r=2):p.drawRoundedRect(QRectF(x,y,w,h),r,r)
    if k=='gross':
        box(7,8,18,20,4);box(6,4,20,4,1);line(7,13,25,13)
        q=QPainterPath(QPointF(19,15.6));q.cubicTo(12,12,8,23,13,24);q.cubicTo(16,25,14,21,18,21);q.cubicTo(22,21,21,17,19,15.6);p.drawPath(q)
    elif k=='micro':
        line(6,28,26,28);line(7,21,18,21);line(15,24,17,27)
        p.save();p.translate(12,10);p.rotate(29);box(-3,-5,6,12,1);line(-2,-8,2,-8);line(-1,9,1,9);p.restore()
        p.drawArc(QRectF(9,10,16,16),-82*16,160*16);p.drawEllipse(QPointF(18,11),2.5,2.5)
    elif k=='identify':
        for a,b in [(1,1),(1,-1),(-1,-1),(-1,1)]:
            line(16+a*12,16+b*6,16+a*12,16+b*10)
            line(16+a*10,16+b*12,16+a*6,16+b*12)
            line(16+a*12,16+b*10,16+a*10,16+b*12)
        glint(p,15,16,9,accent);glint(p,21,10,3.5,accent)
    elif k=='random':
        p.save();p.translate(16,16);p.rotate(-13);box(-10,-10,20,20,4)
        for x,y in [(-5,-5),(5,5),(-5,5),(5,-5),(0,0)]:p.drawEllipse(QPointF(x,y),.82,.82)
        p.restore()
    elif k=='batch':
        box(9,4,18,19);line(5,9,5,27);line(5,27,22,27);line(13,10,23,10);line(13,15,20,15)
    elif k=='chart':
        line(5,5,5,26);line(5,26,28,26)
        for x,g in [(11,16),(17,8),(23,12)]:line(x,21,x,g)
    elif k=='arrow':
        line(6,16,26,16);line(18,8,26,16);line(26,16,18,24)
    p.end()
    return QIcon(img)

class StarTarget(QAbstractButton):
    """Transparent native hit targets, also accessible by keyboard."""
    def __init__(self,parent,name,action):
        super().__init__(parent)
        self.setAccessibleName(name);self.setText(name)
        self.setFocusPolicy(Qt.TabFocus);self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(action)
        self.hovered=False
        self.release_at=None
    def mouseReleaseEvent(self,event):
        self.release_at=QPointF(self.mapToParent(event.pos()))
        super().mouseReleaseEvent(event)
        self.release_at=None
    def enterEvent(self,e):
        self.hovered=True;self.parent().scene.update();super().enterEvent(e)
    def leaveEvent(self,e):
        self.hovered=False;self.parent().scene.update();super().leaveEvent(e)
    def focusInEvent(self,e):
        self.parent().scene.update();super().focusInEvent(e)
    def focusOutEvent(self,e):
        self.parent().scene.update();super().focusOutEvent(e)
    def paintEvent(self,e):pass

class StudyHome(QWidget):
    # x,y at rest and distance from the camera, in scene units.
    coords=[(.242,.307,2.70),(.762,.258,3.30),(.500,.421,2.45),(.666,.704,5.4),
            (.331,.723,4.5),(.125,.586,4.30),(.875,.550,3.8)]
    def __init__(self,main,persist=True):
        super().__init__()
        self.main=main;self.path=None
        self.story=Chronicle()
        self.flight=None;self.flight_time=0.;self.origin=None;self.return_to_last=False
        self.fast=False;self.returned=None
        if persist:
            root=QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
            if root:self.path=Path(root)/'atlas_progress.json'
        self.history=[];self.positions=[]
        if self.path and self.path.is_file():
            try:
                items=json.loads(self.path.read_text(encoding='utf8'))
                self.history=[x for x in items if type(x)==int and 0<=x<len(main.rows)]
            except (ValueError,OSError,TypeError):pass
        self.specs=[
            ('大体标本','导入标本照片','#ffce82'),
            ('病理切片','导入镜下图片','#acdfff'),
            ('单图浏览','拖入图片放大查看','#bcb2ff'),
            ('双图对照','并排查看细节','#7defed'),
            ('使用指南','从这里开始','#c2d6ff'),
            ('大体自测','隐藏文件名','#ffb19a'),
            ('切片自测','隐藏文件名','#91ceff')] if main.free else [
            ('大体标本','%d 个病变   ·   %d 张图'%(len(main.gross.by),len(main.gross.rows)),'#ffce82'),
            ('病理切片','%d 个病变   ·   %d 张图'%(len(main.micro.by),len(main.micro.rows)),'#acdfff'),
            ('图像识别','照片与数字全片','#bcb2ff'),
            ('批量识别','文件夹与多图','#7defed'),
            ('数据与评测','来源与结果','#c2d6ff'),
            ('大体自测','随机抽题','#ffb19a'),
            ('切片自测','随机抽题','#91ceff')]
        self.renderer=context_info()
        self.scene=(GLField if self.renderer else SoftwareField)(self)
        self.stars=[]
        for i,(title,detail,color) in enumerate(self.specs):
            obj=StarTarget(self,title,lambda checked=False,i=i:self.choose(i))
            self.stars.append(obj)
        self.resume=QPushButton(self);self.resume.setCursor(Qt.PointingHandCursor)
        self.resume.setStyleSheet('QPushButton{color:#fff1d5;background:rgba(11,24,52,172);border:1px solid rgba(241,214,173,130);border-radius:20px;padding:9px 18px;font-size:14px;}QPushButton:hover{background:rgba(99,96,133,184);border-color:#ffe6ad;}')
        self.resume.clicked.connect(self.resume_last)
        self.sound_button=SoundButton(main.sound,self)
        self.motion=QPushButton('Ⅱ   暂停星空',self)
        self.motion.setStyleSheet('QPushButton{color:#d9e8ff;background:rgba(6,18,46,110);border:1px solid rgba(186,207,254,85);border-radius:17px;padding:7px 15px;font-size:13px;}QPushButton:hover{background:rgba(75,95,164,145);color:white;}')
        self.motion.setCursor(Qt.PointingHandCursor)
        self.motion.clicked.connect(self.toggle_motion)
        self.refresh()

    def toggle_motion(self):
        f=self.scene;f.motion=not f.motion
        if f.motion:f.timer.start(16 if self.renderer else 35)
        else:
            f.timer.stop();self.returned=None
            self.main.ripple.anim.stop();self.main.ripple.hide()
        self.motion.setText('Ⅱ   暂停星空' if f.motion else '▷   启动星空')
        self.motion.clearFocus();f.update()

    def showEvent(self,e):
        super().showEvent(e)
        self.scene.project()
        if self.scene.motion:self.scene.timer.start(16 if self.renderer else 35)

    def hideEvent(self,e):
        self.scene.timer.stop()
        self.flight=None;self.motion.setEnabled(True)
        for target in self.stars:target.hovered=False
        super().hideEvent(e)

    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.scene.setGeometry(self.rect());self.scene.project()
        self.sound_button.setGeometry(self.width()-264,17,105,36)
        self.motion.setGeometry(self.width()-149,17,118,36)
        self.position_resume()

    def position_resume(self):
        self.resume.setGeometry(round(self.width()*.038),self.height()-62,min(int(self.width()*.337),self.resume.sizeHint().width()+8),40)
    def place(self,centres):
        self.positions=centres
        self.story.core=QPointF(centres[2])
        for i,(b,pt) in enumerate(zip(self.stars,centres)):
            w=162 if i<3 else 128
            hh=152 if i<3 else 133
            if i==2:
                w=int(min(self.width()*.30,self.height()*.47));hh=int(self.height()*.325)
            b.setGeometry(round(pt.x()-w/2),round(pt.y()-(hh*.40 if i==2 else 49)),w,hh)
    def choose(self,index,last=False):
        if self.flight is not None or self.main.reveal is not None:return
        self.return_to_last=last
        if not self.scene.motion or self.fast:
            self.main.sound.play('tab')
            self.open_section(index);return
        self.flight=index;self.flight_time=0.
        self.origin=QPointF(self.positions[index])
        point=None if last else self.stars[index].release_at
        self.contact=point if point is not None else self.origin
        self.main.sound.play('star%d'%index)
        self.started=time.monotonic()
        self.motion.setEnabled(False);self.scene.update()

    def resume_last(self):
        if self.main.free:
            self.choose(2);return
        idx=0
        if self.history and self.main.rows[self.history[-1]]['kind']=='micro':idx=1
        self.choose(idx,True)

    def open_section(self,index):
        if self.return_to_last:self.go()
        elif index<5:self.main.switch(index)
        else:self.quiz(index-5)

    def advance(self,now):
        if self.flight is None:return
        self.flight_time=(now-self.started)/.40
        if self.flight_time<1.22:return
        selected=self.flight
        anchor=QPointF(self.story.core)
        sky=self.grab()
        self.flight=None;self.flight_time=0.
        self.motion.setEnabled(True)
        self.open_section(selected)
        self.main.centralWidget().layout().activate()
        self.main.stack.layout().activate()
        page=self.main.centralWidget().grab()
        self.main.sound.play('open')
        self.main.reveal=PageReveal(self.main,sky,page,anchor)

    def galaxies(self):
        items=[]
        for i,(q,(_,_,color)) in enumerate(zip(self.positions,self.specs)):
            hot=self.stars[i].hovered or self.stars[i].hasFocus()
            size=(227 if i==2 else 73 if i<2 else 52)*min(1.26,self.width()/1280,self.height()/780)
            size*=(1.065 if i==2 else 1.15) if hot else 1.
            a=(.51 if hot else .386) if i==2 else (.58 if hot else .39)
            if self.flight is not None:
                if i==self.flight:
                    u=self.flight_time
                    q=self.story.course(self.origin,u)
                    size*=1.-.66*ease(u);a=.71*(1.-ease((u-.96)*5))
                elif i==2:size*=1.+.23*ease(self.flight_time);a*=1.+.63*ease(self.flight_time)
                else:a*=1.-.79*ease(self.flight_time*2.4)
            items.append((q.x(),q.y(),size,color,a))
        return items

    def draw_map(self,p,seconds):
        if not self.positions:return
        w,h=self.width(),self.height()
        p.setRenderHint(QPainter.TextAntialiasing)
        effect=self.flight_time
        p.save()
        if self.flight is not None:p.setOpacity(1.-.75*ease(effect*2))
        x=w*.035
        glint(p,x+6,34,9,'#f7ddb0')
        ink(p,x+23,39,CHINESE_NAME,14,'#eedcbb',True,False)
        wordmark=QFont('Georgia')
        wordmark.setPixelSize(46 if h>700 else 38)
        wordmark.setBold(True)
        p.setFont(wordmark);p.setPen(QColor('#fffdf9'))
        p.drawText(QPointF(x-1,90 if h>700 else 80),NAME)
        ink(p,x,119 if h>700 else 106,TAGLINE,14,'#c5cfe7',False,False)
        for i,(xx,yy,size,tint,alpha) in enumerate(self.galaxies()):
            if self.flight==i:continue
            pt=self.positions[i]
            name,hint,_=self.specs[i]
            hot=self.stars[i].hovered or self.stars[i].hasFocus()
            p.save();p.translate(pt)
            if not self.scene.spiral:
                halo(p,0,0,size*1.35,tint,137)
                p.save();p.rotate(19*(i%3)-30);p.scale(1,.64)
                p.setPen(QPen(QColor(tint),1.35))
                for j in range(300):
                    t=(j%100)/100.;a=t*5.1+(j//100)*math.tau/3+seconds*.37
                    p.drawPoint(QPointF(t*size*math.cos(a),t*size*math.sin(a)))
                p.restore()
            halo(p,0,0,size*.45,tint,134)
            glint(p,0,0,12 if i<3 else 8,'#fffaf0')
            p.setPen(Qt.NoPen);p.setBrush(QColor('#fff9ef'))
            p.drawEllipse(QPointF(),2.3,2.3)
            if hot:
                p.save();p.rotate(-18)
                p.setPen(QPen(QColor(tint),1.1));p.setBrush(Qt.NoBrush)
                line=QRectF(-size,-size*.63,2*size,1.26*size)
                p.drawArc(line,round(seconds*21*16),16*85)
                p.drawArc(line,round((seconds*21+180)*16),16*85);p.restore()
            y=(98 if i==2 else 74 if i<2 else 58)*min(1.15,h/780.)
            halo(p,0,y-2,109 if i==2 else 86,'#020414',225)
            ink(p,0,y,name,(25 if i==2 else 22 if i<2 else 18)+(1 if hot else 0),'#ffe9bf' if hot else '#fafaff',True)
            ink(p,0,y+22,hint,13,tint)
            p.restore()
        p.restore()
        if self.flight is not None:
            title,_,color=self.specs[self.flight]
            stardust(p,self.contact,effect/1.13,min(110,h*.127),color)
            self.story.transfer(p,self.origin,color,title,effect)
        elif self.returned is not None:
            u=(seconds-self.returned)/.78
            if u>=1.:self.returned=None
            else:stardust(p,self.story.core,u,h*.242,'#d4c8ff')
        x1=w*.405;x2=w-40
        fade=QLinearGradient(0,h-108,0,h)
        fade.setColorAt(0.,QColor(4,6,16,0));fade.setColorAt(.60,QColor(4,6,16,201))
        p.fillRect(QRectF(x1-25,h-108,w-x1+25,108),fade)
        p.setPen(QPen(QColor(214,220,253,63),1.))
        p.drawLine(QPointF(x1,h-88),QPointF(x2,h-88))
        a=self.story.ticker(seconds)
        ink(p,x1,h-55,'医学年表    /    '+a['year'],13,'#c9bde1',True,False)
        ink(p,x1,h-28,a['label'],15,'#faf8ff',True,False)
        status=('免费版   ·   本地看图' if self.main.free else
                '已浏览   %d  /  %d 张'%(len(self.history),len(self.main.rows)))
        ink(p,w-153,h-55,status,14,'#e5e7fb')
        ink(p,w-153,h-29,'仅供课程复习，不能用于临床诊断',12,'#a9afc9')


    def refresh(self):
        if self.main.free:
            self.resume.setText('开始看图    ·    单图浏览    →')
            for i,album in enumerate((self.main.gross,self.main.micro)):
                name,_,tint=self.specs[i]
                self.specs[i]=(name,'已导入 %d 张'%len(album.paths) if album.paths else
                               ('导入标本照片' if i==0 else '导入镜下图片'),tint)
        elif self.history:
            r=self.main.rows[self.history[-1]]
            text='继续复习    ·    '+('大体' if r['kind']=='gross' else '切片')+'    /    '+self.main.book[r['id']]['name']
            self.resume.setToolTip(text)
            self.resume.setText(self.resume.fontMetrics().elidedText(text,Qt.ElideRight,int(self.width()*.337)-75)+'    →')
        else:self.resume.setText('开始复习    ·    大体标本    →')
        self.position_resume();self.scene.update()


    def remember(self,page):
        if not page.current or page.blind or page.preview:return
        row=page.thumbs.currentRow()
        if row<0:return
        i=page.current[row]['i']
        if self.history and self.history[-1]==i:return
        self.history=[x for x in self.history if x!=i]+[i]
        if self.path:
            try:
                self.path.parent.mkdir(exist_ok=True,parents=True)
                tmp=self.path.with_suffix('.tmp')
                tmp.write_text(json.dumps(self.history),encoding='utf8');tmp.replace(self.path)
            except OSError:self.path=None
    def go(self):
        if not self.history:self.main.switch(0);return
        r=self.main.rows[self.history[-1]]
        self.main.atlas.jump(r['id'],r['kind'],r['i'])
    def quiz(self,i):
        page=self.main.stack.widget(i);page.reset_filter();page.random_test();self.main.switch(i)
