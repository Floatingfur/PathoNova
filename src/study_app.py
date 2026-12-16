"""PathoNova: an offline atlas and interactive recognition workbench."""
import os,sys,random,re,csv,html,io,traceback
from pathlib import Path
from PyQt5.QtCore import Qt,QSize,QThread,pyqtSignal,QUrl,QTimer,QStandardPaths
from PyQt5.QtGui import QPixmap,QImage,QIcon,QDesktopServices,QKeySequence,QPainter,QPen,QColor
from PyQt5.QtWidgets import (QApplication,QWidget,QMainWindow,QLabel,QVBoxLayout,QHBoxLayout,
    QFrame,QListWidget,QListWidgetItem,QLineEdit,QComboBox,QPushButton,QStackedWidget,
    QGraphicsView,QGraphicsScene,QSizePolicy,QButtonGroup,QScrollArea,QFileDialog,QMessageBox,
    QAbstractItemView,QTextBrowser,QTableWidget,QTableWidgetItem,QHeaderView,QShortcut,QDialog)
from PIL import Image
from study_vision import ROOT,BUNDLE,load,WSI
from gross_labels import SITE,SITES
from star_feedback import TapRipple
from star_audio import SoundBank,SoundButton
from branding import NAME, CHINESE_NAME, VERSION, import_settings
from star_home import StudyHome,glyph,star_icon

TEXT='#1d2948';TEAL='#5056b5';DIM='#62708b';AMBER='#93501c'
KIND={'micro':'病理切片','gross':'大体标本'}
CHAPTERS='一 二 三 四 五 六 七 八 九 十 十一 十二 十三 十四 十五 十六 十七 十八 十九 二十'.split()
TYPES=('.jpg','.jpeg','.png','.bmp','.webp','.tif','.tiff')+WSI
PICK='图像与数字切片 ('+' '.join('*'+e for e in TYPES)+')'
CSS="""
QWidget{font-family:"Microsoft YaHei UI";font-size:14px;color:#1d2948;}
QMainWindow,QWidget#shell{background:#f3f5fc;}
QFrame#box{background:white;border:1px solid #dce2f1;border-radius:16px;}
QFrame#nav{background:rgba(11,20,51,192);border:0;}
QPushButton,QComboBox,QLineEdit{border:1px solid #dbe1ee;border-radius:7px;padding:8px 13px;background:white;}
QPushButton:hover,QComboBox:hover,QLineEdit:focus{border:1px solid #7d81cf;background:#f6f6ff;}
QPushButton:checked,QPushButton#primary{background:#5056b5;color:white;border:1px solid #5056b5;font-weight:600;}
QPushButton#primary:hover{background:#4248a0;}
QPushButton:disabled{background:#f0f1f7;color:#858da8;border-color:#e9edf7;}
QPushButton#tab{background:transparent;color:#c9d3f0;border:0;font-size:15px;padding:9px 13px;font-weight:500;}
QPushButton#tab:checked{background:#e4e7ff;color:#272d65;font-weight:600;}
QPushButton#tab:hover:!checked{background:#25325e;}
QPushButton#pair{color:#434aaf;background:#ecefff;border:1px solid #c2c9f9;padding:10px;font-size:15px;font-weight:600;}
QPushButton#pair:hover{background:#dfe4ff;border:1px solid #7d81cf;}
QPushButton#pair:disabled{background:#f4f6fb;color:#697794;border-color:#e2e7f4;}
QComboBox{padding-right:29px;}
QComboBox::drop-down{border:0;width:28px;background:#edf0fb;border-top-right-radius:7px;border-bottom-right-radius:7px;}
QComboBox::down-arrow{image:none;width:0;height:0;}
QListWidget,QTableWidget,QTextBrowser,QScrollArea {border:0;background:transparent;outline:none;}
QListWidget::item{border-radius:6px;padding:10px 9px;margin:2px 1px;color:#344364;}
QListWidget::item:selected{color:#4349aa;background:#e8ebff;font-weight:600;}
QListWidget::item:hover:!selected{background:#f3f5fb;}
QListWidget#thumbs::item{padding:4px;margin:2px;border:2px solid transparent;border-radius:7px;}
QListWidget#thumbs::item:selected{border-color:#7378da;background:#e9ebff;}
QTableWidget{gridline-color:#e0e6f4;alternate-background-color:#f2f5ff;selection-background-color:#dce3ff;selection-color:#1b235d;}
QHeaderView::section{background:#e9edfb;padding:8px;border:0;font-weight:600;}
QScrollBar:vertical{width:9px;background:transparent;}
QScrollBar:horizontal{height:9px;background:transparent;}
QScrollBar::handle{background:#c7cee6;border-radius:4px;min-height:20px;min-width:20px;}
QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0;}
QPushButton#shortcut{padding:15px 8px;border-radius:13px;color:#354368;font-weight:600;}
QPushButton#shortcut:hover{border-color:#9ca5dc;background:#fafaff;}
QComboBox QAbstractItemView{background:#fff;color:#283459;selection-color:#292f6c;selection-background-color:#e8ecff;}
QToolTip{padding:6px;background:#1d2948;color:white;border:0;}
"""
def label(text='',size=14,color=TEXT,bold=False,wrap=False):
    w=QLabel(text);w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)
    w.setStyleSheet('font-size:%dpx;color:%s;font-weight:%s;background:transparent;border:none;'%(size,color,'600' if bold else '400'))
    if wrap:w.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);w.setMinimumWidth(24)
    return w
def button(text,action=None,style=''):
    b=QPushButton(text);b.setCursor(Qt.PointingHandCursor);b.setObjectName(style)
    if action:b.clicked.connect(action)
    return b
def row(*widgets):
    box=QHBoxLayout();box.setSpacing(9)
    for w in widgets:
        if w is None:box.addStretch()
        else:box.addWidget(w)
    return box
def layout(w,pad=16,gap=12):
    v=QVBoxLayout(w);v.setContentsMargins(pad,pad,pad,pad);v.setSpacing(gap);return v
def panel(pad=16,gap=12):
    p=QFrame();p.setObjectName('box')
    return p,layout(p,pad,gap)
def clear(l):
    while l.count():
        a=l.takeAt(0)
        if a.widget():
            # A transition can grab this panel before Qt processes deferred deletes.
            a.widget().hide()
            a.widget().deleteLater()
        if a.layout():clear(a.layout())
def qpix(pil):
    im=pil.convert('RGB');raw=im.tobytes()
    return QPixmap.fromImage(QImage(raw,im.width,im.height,im.width*3,QImage.Format_RGB888).copy())
def chapter_sort(s):
    return CHAPTERS.index(s.split('章')[0][1:]) if '章' in s else 99
def clean(s):
    return ''.join(s.lower().split()).replace('粘','黏').replace('食道','食管')
class Selector(QComboBox):
    """Styled Qt drop-downs can lose their platform arrow under Fusion."""
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(TEAL if self.isEnabled() else DIM),2,Qt.SolidLine,Qt.RoundCap))
        x,y=self.width()-15,self.height()//2
        p.drawLine(x-4,y-2,x,y+2)
        p.drawLine(x,y+2,x+4,y-2)
        p.end()
class Viewer(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self));self.pic=None
        self.setStyleSheet('background:#171c2c;border:0;border-radius:10px;')
        self.setMinimumSize(160,150)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setToolTip('滚轮放大，拖动平移，双击复位')
    def put(self,pix):
        self.scene().clear(); self.pic=None
        if pix and not pix.isNull():
            self.pic=self.scene().addPixmap(pix)
            self.setSceneRect(self.pic.boundingRect());self.reset()
    def paintEvent(self,event):
        super().paintEvent(event)
        if not self.pic and getattr(self,'prompt',False):
            p=QPainter(self.viewport())
            cx=self.viewport().width()//2;cy=self.viewport().height()//2
            glyph('identify','#b6c5ff',47).paint(p,cx-24,cy-50,48,48)
            p.setPen(QColor('#d9e2ff'))
            p.drawText(0,cy+6,self.viewport().width(),30,Qt.AlignCenter,'拖入图片，或点击上方「选择图片」')
            p.end()
    def reset(self):
        if self.pic:self.fitInView(self.sceneRect(),Qt.KeepAspectRatio)
        self.zoom=0
    def resizeEvent(self,e):super().resizeEvent(e);self.reset()
    def mouseDoubleClickEvent(self,e):self.reset()
    def wheelEvent(self,e):
        if not self.pic:return
        by=1 if e.angleDelta().y()>0 else -1
        if 0<=self.zoom+by<=12:
            self.zoom+=by;self.scale(1.23**by,1.23**by)
        e.accept()

class Evidence(QScrollArea):
    def __init__(self):
        super().__init__();self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumWidth(230)
        self.body=QWidget()
        self.body.setStyleSheet('background:transparent;')
        self.v=layout(self.body,2,13);self.setWidget(self.body)
    def show_card(self,card,kind,hide=False,note='',title=''):
        clear(self.v)
        if hide:
            self.v.addWidget(label('先看图，默写依据',18,TEAL,True,True))
            self.v.addWidget(label('想好病名后，按形态、分布和结构变化逐点回忆。',14,DIM,False,True))
        else:
            if title:self.v.addWidget(label(title,18,TEXT,True,True))
            self.v.addWidget(label(('镜下' if kind=='micro' else '大体')+'诊断依据' if card.get(kind+'_pages') else '正常对照',17,TEAL,True))
            for i,s in enumerate(card[kind]):
                n=label('%02d'%(i+1),13,TEAL,True)
                n.setAlignment(Qt.AlignTop);n.setContentsMargins(0,3,3,0)
                self.v.addLayout(row(n,label(s,16,TEXT,False,True)))
            pg=card.get(kind+'_pages')
            if pg:
                self.v.addWidget(label('《病理学》第 10 版  ·  第 '+pg+' 页',13,DIM,False,True))
                self.v.addWidget(label(card['chapter'],13,DIM,False,True))
            for s in [card.get(kind+'_note',''),note]:
                if s:self.v.addWidget(label(s,13,AMBER,False,True))
        self.v.addStretch()
        self.verticalScrollBar().setValue(0)

class AtlasIndex:
    """Local atlas records only. Companion links require an identical lesion ID."""
    def __init__(self,window):
        self.window=window
        self.rows=window.rows
        self.by={}
        for r in self.rows:
            self.by.setdefault(r['id'],[]).append(r)
        self.pages={kind:Atlas(window,self,kind) for kind in ('gross','micro')}

    def jump(self,k,kind,index=None):
        page=self.pages.get(kind)
        if not page or k not in page.by:return
        page.preview=None
        page.set_selection(k,index)
        self.window.switch(self.window.stack.indexOf(page))

    def follow(self,source):
        if source.preview:
            target=source.preview[0]
        else:
            target=self.pages[source.other]
            candidates=source.companions()
            if not candidates:return
            # The other tab may already contain a search, a selected image or a
            # hidden-answer quiz. Restore it when leaving this comparison.
            saved=target.selection()
            target.set_selection(source.active,candidates[0]['i'])
            target.preview=(source,saved)
            target.update_pair()
        self.window.switch(self.window.stack.indexOf(target))


class Atlas(QWidget):
    def __init__(self,window,index,kind):
        super().__init__()
        self.main=window;self.index=index;self.book=window.book
        self.kind=kind
        self.other='micro' if kind=='gross' else 'gross'
        self.rows=[r for r in index.rows if r['kind']==kind]
        self.by={}
        for r in self.rows:self.by.setdefault(r['id'],[]).append(r)
        self.keys=sorted(self.by,key=lambda k:chapter_sort(self.book[k]['chapter']))
        self.blind=False;self.active=None;self.current=[];self.preview=None;self.restoring=False
        body=QHBoxLayout(self);body.setContentsMargins(0,0,0,0);body.setSpacing(15)
        self.left,v=panel(13,10);self.left.setFixedWidth(292)
        body.addWidget(self.left)
        self.count=label('',13,DIM)
        v.addLayout(row(label('大体目录' if kind=='gross' else '切片目录',19,TEXT,True),None,self.count))
        self.search=QLineEdit();self.search.setPlaceholderText('搜索病名、别名或'+('大体' if kind=='gross' else '镜下')+'特征')
        self.search.setClearButtonEnabled(True);v.addWidget(self.search)
        self.chapter=Selector();self.chapter.addItem('全部教材章节')
        self.chapter.addItems(sorted({self.book[k]['chapter'] for k in self.keys},key=chapter_sort))
        self.chapter.setMinimumWidth(0);self.chapter.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.chapter.view().setMinimumWidth(330)
        v.addWidget(self.chapter)
        self.filter=Selector()
        self.filter.addItem('全部资料','all')
        self.filter.addItem('仅可自测的图片','quiz')
        if any(not r['page'] for r in self.rows) and any(r['page'] for r in self.rows):
            self.filter.addItem('仅考试资料','exam')
        for src in sorted({r['source'] for r in self.rows}):
            self.filter.addItem(src,('source',src))
        if any('需核对' in r['note'] for r in self.rows):
            self.filter.addItem('需核对的图片','verify')
        v.addWidget(self.filter)
        self.list=QListWidget();self.list.setWordWrap(True);self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.list,1)
        v.addWidget(button('清空筛选',self.reset_filter))
        right,rv=panel(18,12);body.addWidget(right,1)
        self.caption=label('',13,TEAL,True)
        self.title=label('',22,TEXT,True,True)
        self.quiz=button('随机自测',self.random_test)
        self.quiz.setIcon(glyph('random',size=20))
        self.reveal=button('遮住答案',self.toggle,'primary')
        rv.addLayout(row(self.caption,None,self.quiz,self.reveal))
        self.prev=button('上一张',lambda:self.move(-1))
        self.next=button('下一张',lambda:self.move(1))
        self.position=label('',14,DIM,True)
        heading=row(self.title,self.position,self.prev,self.next);heading.setStretch(0,1)
        rv.addLayout(heading)
        middle=QHBoxLayout();middle.setSpacing(17)
        self.viewer=Viewer();middle.addWidget(self.viewer,7)
        sidebar=QVBoxLayout();sidebar.setSpacing(9)
        self.pair=button('',lambda:self.index.follow(self),'pair')
        self.pair_hint=label('',13,DIM,False,True)
        self.pair.setIcon(glyph(self.other,size=21))
        sidebar.addWidget(self.pair);sidebar.addWidget(self.pair_hint)
        self.points=Evidence();sidebar.addWidget(self.points,1)
        middle.addLayout(sidebar,4)
        rv.addLayout(middle,1)
        self.meta=label('',13,DIM,False,True)
        rv.addLayout(row(self.meta,button('复位',self.viewer.reset)))
        self.thumbs=QListWidget();self.thumbs.setObjectName('thumbs')
        self.thumbs.setViewMode(QListWidget.IconMode);self.thumbs.setMovement(QListWidget.Static)
        self.thumbs.setFlow(QListWidget.LeftToRight);self.thumbs.setWrapping(False)
        self.thumbs.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.thumbs.setIconSize(QSize(91,66));self.thumbs.setFixedHeight(98)
        self.thumbs.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rv.addWidget(self.thumbs)
        self.thumbs.currentRowChanged.connect(self.display)
        self.search.textChanged.connect(self.refresh);self.chapter.currentIndexChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.list.currentRowChanged.connect(self.select)
        self.refresh()
        if 'liver_steatosis' in self.filtered:self.list.setCurrentRow(self.filtered.index('liver_steatosis'))

    def selection(self):
        index=self.current[self.thumbs.currentRow()]['i'] if self.current else None
        return (self.active,index,self.search.text(),self.chapter.currentIndex(),
                self.filter.currentIndex(),self.blind)

    def set_selection(self,k,index=None,search='',chapter=0,source=0,blind=False):
        # QLineEdit also listens to its own textChanged signal for the clear icon.
        self.restoring=True
        try:
            self.search.setText(search);self.chapter.setCurrentIndex(chapter);self.filter.setCurrentIndex(source)
        finally:self.restoring=False
        self.refresh()
        if k not in self.filtered:return
        self.list.setCurrentRow(self.filtered.index(k))
        i=next((i for i,r in enumerate(self.current) if r['i']==index),0)
        self.blind=blind
        self.thumbs.setCurrentRow(i);self.display(i)

    def leave_preview(self):
        if self.preview:
            _,saved=self.preview
            self.preview=None
            self.set_selection(*saved)

    def reset_filter(self):
        self.set_selection(self.active)

    @staticmethod
    def testable(r):
        return r['split']!='study' and '需核对' not in r['note']

    def matches(self,r):
        f=self.filter.currentData()
        return (f=='all' or f=='quiz' and self.testable(r) or f=='exam' and r['page']>0
                or f=='verify' and '需核对' in r['note'] or f==('source',r['source']))

    def refresh(self,*args):
        if self.restoring:return
        self.preview=None
        needle=clean(self.search.text());self.filtered=[];priority=[]
        prev=self.active
        for k in self.keys:
            c=self.book[k]
            if self.chapter.currentIndex() and c['chapter']!=self.chapter.currentText():continue
            if not any(self.matches(r) for r in self.by[k]):continue
            names=[c['name']]+c['aliases']
            if any(needle in clean(name) for name in names):priority.append(k)
            elif any(needle in clean(s) for s in c[self.kind]):self.filtered.append(k)
        if needle:
            priority.sort(key=lambda k:0 if needle in [clean(t) for t in [self.book[k]['name']]+self.book[k]['aliases']] else 1 if needle in clean(self.book[k]['name']) else 2)
        self.filtered=priority+self.filtered
        rows=[r for k in self.filtered for r in self.by[k] if self.matches(r)]
        self.quiz_items=[r for r in rows if self.testable(r)]
        self.quiz.setEnabled(bool(self.quiz_items))
        self.quiz.setToolTip('当前筛选中有 %d 张可自测'%len(self.quiz_items) if self.quiz_items else '没有可自测图片。请调整筛选条件。')
        self.count.setText('%d 项 · %d 张'%(len(self.filtered),len(rows)))
        self.list.blockSignals(True);self.list.clear()
        for k in self.filtered:
            it=QListWidgetItem(self.book[k]['name'])
            it.setToolTip(self.book[k]['name']);self.list.addItem(it)
        self.list.blockSignals(False)
        if self.filtered:
            i=self.filtered.index(prev) if prev in self.filtered and not needle else 0
            self.list.setCurrentRow(i);self.list.scrollToItem(self.list.item(i))
        else:self.select(-1)

    def select(self,i):
        self.preview=None;self.blind=False
        self.left.show();self.thumbs.show();self.reveal.setText('遮住答案')
        if i<0 or i>=len(self.filtered):
            self.active=None;self.current=[];self.thumbs.clear()
            self.title.setText('没有符合条件的'+KIND[self.kind])
            self.viewer.put(None);clear(self.points.v);self.meta.clear();self.caption.clear();self.position.clear()
            for b in (self.reveal,self.quiz,self.prev,self.next):b.setDisabled(True)
            self.pair.hide();self.pair_hint.hide()
            return
        self.active=self.filtered[i]
        self.current=[r for r in self.by[self.active] if self.matches(r)]
        self.thumbs.blockSignals(True);self.thumbs.clear()
        for r in self.current:
            it=QListWidgetItem(QIcon(str(BUNDLE/'atlas'/('s%d.jpg'%r['i']))),'')
            it.setSizeHint(QSize(101,78));self.thumbs.addItem(it)
        self.thumbs.blockSignals(False)
        self.thumbs.setCurrentRow(0)

    def companions(self):
        if not self.current or '需核对' in self.current[self.thumbs.currentRow()]['note']:return []
        return [r for r in self.index.by[self.active] if r['kind']==self.other and '需核对' not in r['note']]

    def update_pair(self):
        self.pair.setVisible(not self.blind);self.pair_hint.setVisible(not self.blind)
        if self.blind:return
        name='切片' if self.other=='micro' else '大体标本'
        self.pair.setEnabled(True)
        if self.preview:
            self.pair.setText('返回原'+name+'    ‹')
            hint='返回刚才浏览的'+name+'，保留筛选和图片位置。'
        elif self.companions():
            self.pair.setText('查看对应'+name+'    ›')
            hint='按同一病变配对，未必来自同一病例。'
        else:
            self.pair.setDisabled(True);self.pair.setText('查看对应'+name)
            if '需核对' in self.current[self.thumbs.currentRow()]['note']:
                hint='当前题签需核对，暂不配对。'
            elif any(r['kind']==self.other for r in self.index.by[self.active]):
                hint='同名'+name+'的题签均需核对，暂不配对。'
            else:hint='本地未收录该病变的'+name+'。'
        self.pair_hint.setText(hint);self.pair.setToolTip(hint)

    def display(self,i):
        if i<0 or i>=len(self.current):return
        r=self.current[i];c=self.book[self.active]
        prefix='q' if self.blind and r.get('quiz') else ''
        self.viewer.put(QPixmap(str(BUNDLE/'atlas'/(prefix+'%d.jpg'%r['i']))))
        self.thumbs.setVisible(not self.blind);self.left.setVisible(not self.blind)
        self.title.setText('请判断病变并默写依据' if self.blind else c['name'])
        self.caption.setText(KIND[self.kind]+' · 看图自测' if self.blind else c['chapter'])
        self.position.setText('' if self.blind else '%d / %d'%(i+1,len(self.current)))
        self.reveal.setText('查看答案' if self.blind else '遮住答案')
        self.reveal.setEnabled(True)
        self.update_pair()
        self.points.show_card(c,self.kind,self.blind,r['note'])
        src=r['source']+('  第 %d 页'%r['page'] if r['page'] else '')
        state={'study':'仅复习','train':'训练样本','val':'验证样本','test':'留出样本'}[r['split']]
        if hasattr(self.main,'home') and self.isVisible() and self.main.stack.currentWidget() is self:self.main.home.remember(self)
        if self.kind=='gross' and r['split']=='val':state='验证后复训'
        self.meta.setText('滚轮放大，双击复位' if self.blind else src+'    ·    '+state+'    ·    滚轮放大，拖动平移')
        for b in (self.prev,self.next):b.setEnabled(len(self.positions())>1)

    def positions(self):
        # While self-testing, do not cycle into unreviewed or annotated study photos.
        return [i for i,r in enumerate(self.current) if not self.blind or self.testable(r)]

    def move(self,step):
        positions=self.positions()
        i=self.thumbs.currentRow()
        if i in positions:self.thumbs.setCurrentRow(positions[(positions.index(i)+step)%len(positions)])
        elif positions:self.thumbs.setCurrentRow(positions[0 if step>0 else -1])

    def toggle(self):
        if self.active:
            self.blind=not self.blind;self.display(self.thumbs.currentRow())

    def random_test(self):
        if not self.quiz_items:return
        self.preview=None
        r=random.choice(self.quiz_items)
        self.list.setCurrentRow(self.filtered.index(r['id']))
        self.blind=True
        i=self.current.index(r);self.thumbs.setCurrentRow(i);self.display(i)


def match_name(d):
    ref=d.get('match')
    if not ref:return ''
    return ('疑似同图 · ' if ref.get('geometry') else '')+ref['name']+(' · 待核对' if '需核对' in ref.get('note','') else '')

class Job(QThread):
    result=pyqtSignal(int,object)
    def __init__(self,window,items,mode,site):
        super().__init__(window);self.main=window;self.items=items;self.mode=mode;self.site=site
    def run(self):
        for i,path in enumerate(self.items):
            if self.isInterruptionRequested():break
            try:
                if self.main.engine is None:
                    from study_engine import StudyEngine
                    self.main.engine=StudyEngine()
                d=self.main.engine.predict(path,self.mode,self.site)
                if len(self.items)>1:d.pop('preview')
                self.result.emit(i,d)
            except Exception as exc:
                self.result.emit(i,dict(error=str(exc)))

class Recognize(QWidget):
    def __init__(self,main,batch=False):
        super().__init__();self.main=main;self.batch=batch
        self.busy=False;self.paths=[];self.results={};self.job=None
        self.setAcceptDrops(True)
        root=layout(self,0)
        self.mode=Selector()
        for name,k in [('自动区分类型','auto'),('切片 · 局部视野','micro'),('切片 · 全景','overview'),('大体标本','gross')]:self.mode.addItem(name,k)
        self.open=button('添加图片' if batch else '选择图片',self.pick,'primary')
        self.export=button('导出 CSV' if batch else '导出报告',self.save)
        self.export.setEnabled(False)
        self.title=label('批量识别' if batch else '图像识别',21,TEXT,True)
        self.site=Selector()
        self.site.addItem('全部部位','')
        groups=load(BUNDLE/'report.json')['models']['gross']['groups'] if (BUNDLE/'report.json').is_file() else {}
        for site in SITES:
            count=sum(SITE.get(k)==site for k in groups)
            if count>=2:self.site.addItem(site,site)
        self.site.setToolTip('已知器官时可缩小大体候选范围。识别新图前请确认部位，未提供线索时选全部部位。')
        self.site.hide()
        self.mode.currentIndexChanged.connect(self.mode_changed)
        bar=row(self.title,None,self.mode,self.site,self.open)
        self.actions=[self.mode,self.site,self.open]
        if batch:
            folder=button('选择文件夹',self.folder);reset=button('清空',self.empty)
            self.stop=button('停止',self.cancel);self.stop.setDisabled(True)
            self.actions+=[folder,reset]
            for b in (folder,reset,self.stop):bar.addWidget(b)
        else:
            self.paste=button('粘贴图片',self.clipboard)
            self.again=button('重新识别',self.rerun);self.again.setDisabled(True)
            self.actions+=[self.paste,self.again]
            bar.addWidget(self.paste);bar.addWidget(self.again)
            QShortcut(QKeySequence.Paste,self,activated=self.clipboard,context=Qt.WidgetWithChildrenShortcut)
        bar.addWidget(self.export);root.addLayout(bar)
        self.status=label('可拖入 JPG、PNG、TIFF、SVS 等图像。数字全片仅抽样，结果限于训练类别。',14,DIM,False,True)
        root.addWidget(self.status)
        if batch:
            host,v=panel()
            self.table=QTableWidget(0,6);self.table.setHorizontalHeaderLabels(['文件名','类型','课程原图匹配','模型首选','其他候选','复核提示'])
            self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.table.setEditTriggers(QAbstractItemView.NoEditTriggers);self.table.setAlternatingRowColors(True)
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.table.setWordWrap(True)
            self.table.cellDoubleClicked.connect(self.inspect)
            v.addWidget(self.table,1);v.addWidget(label('双击任一行可重新查看大图与教材依据。',13,DIM))
            root.addWidget(host,1)
        else:
            body=QHBoxLayout();body.setSpacing(14)
            host,v=panel()
            self.same=button('',self.match,'pair');self.same.hide();v.addWidget(self.same)
            self.viewer=Viewer();self.viewer.prompt=True;v.addWidget(self.viewer,1)
            self.info=label('拖入一张切片或大体照片，或按 Ctrl + V 粘贴',14,DIM,False,True)
            v.addLayout(row(self.info,button('复位',self.viewer.reset)))
            body.addWidget(host,7)
            host,v=panel()
            self.caption=label('识别候选',17,TEAL,True,True)
            v.addWidget(self.caption)
            self.choices=QListWidget();self.choices.setFixedHeight(205)
            self.choices.setStyleSheet('QListWidget::item{padding:6px;}')
            self.choices.currentRowChanged.connect(self.show_result)
            v.addWidget(self.choices)
            self.warning=label('点选候选可查看相应的教材依据。',13,AMBER,False,True)
            v.addWidget(self.warning)
            self.points=Evidence();v.addWidget(self.points,1)
            self.lookup=button('查看本地图谱',self.jump)
            self.lookup.setDisabled(True);v.addWidget(self.lookup)
            body.addWidget(host,5);root.addLayout(body,1)
    def mode_changed(self):
        on=self.mode.currentData()=='gross'
        self.site.setVisible(on)
        if not on:self.site.setCurrentIndex(0)
    def pick(self):
        if self.batch:files=QFileDialog.getOpenFileNames(self,'添加图片','',PICK)[0]
        else:files=[QFileDialog.getOpenFileName(self,'选择图片','',PICK)[0]]
        if files and files[0]:self.start(files)
    def clipboard(self):
        if self.busy:return
        c=QApplication.clipboard()
        if c.mimeData() and c.mimeData().hasUrls():
            files=[u.toLocalFile() for u in c.mimeData().urls() if u.isLocalFile()]
            if files:return self.start(files[:1])
        pix=c.image()
        if pix.isNull():self.status.setText('剪贴板中没有图片。');return
        im=pix.convertToFormat(QImage.Format_RGBA8888);ptr=im.bits();ptr.setsize(im.byteCount())
        self.start([Image.frombytes('RGBA',(im.width(),im.height()),bytes(ptr)).convert('RGB')])
    def dragEnterEvent(self,e):
        if not self.busy and e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        paths=[u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:self.start(paths)
    def folder(self):
        path=QFileDialog.getExistingDirectory(self,'选择图片文件夹')
        if path:self.start([str(p) for p in sorted(Path(path).iterdir()) if p.suffix.lower() in TYPES])
    def cancel(self):
        if self.job:self.job.requestInterruption()
    def empty(self):
        self.table.setRowCount(0);self.paths=[];self.results={};self.export.setEnabled(False)
        self.status.setText('添加图片后自动开始识别。')
    def inspect(self,i,j):
        if self.busy:return
        self.main.switch(self.main.stack.indexOf(self.main.single))
        item=self.results.get(i,{})
        mode=item.get("mode",self.mode.currentData())
        self.main.single.mode.setCurrentIndex(self.main.single.mode.findData(mode))
        self.main.single.site.setCurrentIndex(max(0,self.main.single.site.findData(item.get("site",""))))
        self.main.single.start([self.paths[i]])
    def rerun(self):
        if self.paths:self.start(self.paths[:1])
    def start(self,paths):
        if self.busy or self.main.active_job:
            self.status.setText('已有识别任务，请稍后重试。');return
        if not paths:self.status.setText('此文件夹内没有支持的图片。');return
        if not self.batch:
            self.results={};self.paths=[];paths=paths[:1];self.viewer.put(None)
            self.choices.clear();self.lookup.setDisabled(True);clear(self.points.v)
            self.same.hide();self.warning.clear();self.info.clear();self.caption.setText('正在分析图像…')
        self.offset=len(self.paths)
        self.paths+=paths
        if self.batch:
            self.table.setRowCount(len(self.paths))
            for i,path in enumerate(paths):self.table.setItem(i+self.offset,0,QTableWidgetItem(Path(path).name))
            self.stop.setEnabled(True)
        for b in self.actions:b.setDisabled(True)
        self.export.setDisabled(True);self.busy=True
        self.status.setText('正在本机处理，首次加载模型需要几秒…')
        self.job=Job(self.main,paths,self.mode.currentData(),self.site.currentData());self.main.active_job=self.job
        self.job.result.connect(self.receive);self.job.finished.connect(self.end)
        self.job.start()
    def receive(self,index,d):
        i=self.offset+index;self.results[i]=d
        if self.batch:
            if 'error' in d:values=['—','','识别失败','',d['error']]
            else:values=[KIND[d['kind']],match_name(d) or '—',d['top'][0]['name'],'、'.join(a['name'] for a in d['top'][1:3]),d['note']]
            for col,value in enumerate(values,1):
                it=QTableWidgetItem(value);it.setToolTip(value);self.table.setItem(i,col,it)
            self.table.resizeRowToContents(i);self.status.setText('已处理 %d / %d 张'%(len(self.results),len(self.paths)))
            return
        if 'error' in d:
            self.caption.setText('未能识别');self.status.setText(d['error']);return
        self.status.setText('已完成 · %s  /  %.2f 秒  /  %s'%(KIND[d['kind']],d['elapsed'],
                ('全片缩略图与 %d 个组织区'%d['tiles']) if d['tiles'] else ('全图、等比视图与局部' if d['kind']=='gross' else '全图与 4 个局部视野')))
        self.viewer.put(qpix(d['preview']))
        if d.get('match'):
            ref=d['match'];suffix=' · 待核对' if '需核对' in ref['note'] else ''
            title='疑似同一原图  ·  ' if ref.get('geometry') else '本地原图匹配  ·  '
            self.same.setText(title+ref['name']+suffix+'   ›')
            self.same.setIcon(glyph('identify',size=20))
            self.same.setToolTip('按图像内容匹配课程题签，独立于右侧模型候选。点击核对原图。')
            self.same.show()
        self.info.setText(('剪贴板图片' if isinstance(self.paths[0],Image.Image) else Path(self.paths[0]).name)+'   ·   滚轮缩放')
        self.caption.setText('模型候选  ·  '+(d['site'] or KIND[d['kind']]))
        self.warning.setText(d['note'])
        for j,t in enumerate(d['top']):
            it=QListWidgetItem('%02d    %s'%(j+1,t['name']))
            it.setToolTip('该类别有 %d 个训练来源组'%t['groups']);self.choices.addItem(it)
        ref=d.get('match')
        if ref and ref['kind']==d['kind']=='gross' and '需核对' not in ref['note']:
            self.choices.setCurrentRow(-1)
            self.points.show_card(self.main.book[ref['id']],'gross',title='课程题签  ·  '+ref['name'])
            self.lookup.setEnabled(True);self.lookup.setText('核对课程原图')
            self.warning.setText(('模型首选与课程题签不同。' if ref['id']!=d['top'][0]['id'] else '')+
                '下方为匹配原题的依据。点选上方候选可切换。')
        else:self.choices.setCurrentRow(0)
    def end(self):
        self.busy=False;self.main.active_job=None
        for b in self.actions:b.setEnabled(True)
        self.export.setEnabled(any('error' not in r for r in self.results.values()) or self.batch and bool(self.results))
        if self.batch:
            self.stop.setDisabled(True)
            for i in range(self.offset,len(self.paths)):
                if i not in self.results:
                    self.results[i]=dict(error='已停止')
                    self.table.setItem(i,3,QTableWidgetItem('已停止'))
            self.status.setText('完成 %d 张，失败或停止 %d 张。'%(sum('error' not in r for r in self.results.values()),sum('error' in r for r in self.results.values())))
        self.job.deleteLater();self.job=None
    def show_result(self,i):
        if i<0:return
        d=self.results[0];k=d['top'][i]['id']
        self.warning.setText(d['note'])
        self.points.show_card(self.main.book[k],d['kind'],title=('模型候选  ·  '+d['top'][i]['name']) if d.get('match') else '')
        ok=k in self.main.atlas.pages[d['kind']].by
        self.lookup.setEnabled(ok);self.lookup.setText('对照本地考试图' if ok else '此类没有同类型本地例图')
    def match(self):
        ref=self.results[0]['match']
        self.main.atlas.jump(ref['id'],ref['kind'],ref['index'])
    def jump(self):
        d=self.results[0]
        if self.choices.currentRow()<0:
            if d.get('match'):self.match()
            return
        self.main.atlas.jump(d['top'][self.choices.currentRow()]['id'],d['kind'])
    def save(self):
        ext='csv' if self.batch else 'html'
        file=QFileDialog.getSaveFileName(self,'保存复习记录','病理复习记录.'+ext,ext.upper()+' (*.'+ext+')')[0]
        if not file:return
        try:
            if self.batch:
                with open(file,'w',encoding='utf-8-sig',newline='') as out:
                    w=csv.writer(out);w.writerow(['文件','类型','课程原图匹配','模型候选1','模型候选2','模型候选3','复核提示'])
                    for i,d in sorted(self.results.items()):
                        name=Path(self.paths[i]).name
                        if name.startswith(('=','-','@','+')):name="'"+name
                        w.writerow([name,'','','','','',d['error']] if 'error' in d else [name,KIND[d['kind']],match_name(d)]+([a['name'] for a in d['top']]+['']*3)[:3]+[d['note']])
            else:
                import base64
                d=self.results[0];buff=io.BytesIO();d['preview'].save(buff,'JPEG',quality=91)
                out=['<meta charset="utf-8"><style>body{font:16px/1.7 Microsoft YaHei;max-width:840px;margin:auto;color:#1d2948}</style>',
                    '<h1>PathoNova · 病理复习记录 · '+KIND[d['kind']]+'</h1><p>仅作课程复习，不能用于临床诊断。'+html.escape(d['note'])+'</p>',
                    '<img style="max-width:100%;max-height:500px" src="data:image/jpeg;base64,'+base64.b64encode(buff.getvalue()).decode()+'">']
                if d.get('match'):
                    ref=d['match']
                    out.append('<h2>课程原图匹配 · '+html.escape(match_name(d))+'</h2>')
                    if '需核对' not in ref.get('note',''):
                        card=self.main.book[ref['id']]
                        out.append('<ul>'+''.join('<li>'+html.escape(t)+'</li>' for t in card[ref['kind']])+'</ul>')
                        out.append('《病理学》第10版，第 '+html.escape(card[ref['kind']+'_pages'])+' 页')
                    out.append('<p>以下模型候选独立排序，可能与原题不同。</p>')
                for j,t in enumerate(d['top']):
                    c=self.main.book[t['id']];kind=d['kind']
                    pg=c[kind+'_pages']
                    out.append('<h2>%d. %s</h2><ul>'%(j+1,html.escape(c['name']))+''.join('<li>'+html.escape(s)+'</li>' for s in c[kind])+'</ul>')
                    out.append(('《病理学》第10版，第 '+pg+' 页' if pg else '')+' '+html.escape(c.get(kind+'_note','')))
                Path(file).write_text(''.join(out),encoding='utf8')
            self.status.setText('已保存到 '+file)
        except OSError as exc:QMessageBox.warning(self,'保存失败',str(exc))


class Report(QTextBrowser):
    def __init__(self,w):
        super().__init__()
        self.setOpenExternalLinks(True)
        self.setStyleSheet('QTextBrowser{background:white;border:1px solid #dbe0ef;padding:20px;border-radius:12px;}')
        stats=load(BUNDLE/'report.json') if (BUNDLE/'report.json').is_file() else None
        if not stats:
            self.setPlainText('未找到模型评测记录。');return
        gross=stats['models']['gross'];micro=stats['models']['micro']
        stats_html=''
        for k,name in [('router_test','自动区分切片与大体'),('photos','课程切片 · 按拍摄组留出'),
                       ('gross_test','大体 · 按标本组留出'),('gross_exam','其中 · 考试资料大体'),
                       ('micro_test','全部常规镜下测试图'),('normal','正常参考 · 按原片留出'),
                       ('wsi_overview','TCGA · 仅用全景图'),('wsi_bag','TCGA · 全景及局部'),
                       ('hiesd','HiESD · 补样后按患者复测'),('colon','CRC-VAL · 结肠局部')]:
            r=stats['evaluation'].get(k)
            if not r:continue
            stats_html+='<tr><td>'+name+'</td><td>%d</td><td>%d / %d</td><td>%.1f%%</td><td>%s</td></tr>'%(
                r['classes'],r['correct'],r['n'],r['top1']*100,'%.1f%%'%(r['top3']*100) if k not in ['router_test','normal'] else '—')
        sub=stats['evaluation']['micro_test']
        normal_note='镜下留出集的 %d 张病变图中，%d 张被排在正常对照首位。'%(sub['n']-sub['normal_n'],sub['false_normal'])
        colon=stats['evaluation'].get('colon')
        if colon:
            normal_note+='另测结肠局部图，%d / %d 张正常黏膜被判为病变，%d / %d 张腺癌被判为正常。'%(colon['missed_normal'],colon['normal_n'],colon['false_normal'],colon['n']-colon['normal_n'])
        update=''
        if 'gross_update' in stats:
            revision=stats['gross_update']
            before=stats['previous_gross']['gross_test'];after=stats['evaluation']['gross_test']
            missing='、'.join(w.book[k]['name'] for k in revision['missing'])
            update=('<h3>大体标本 · 版本对照</h3>'
                '<p>补入 %d 张有许可记录的公开标本，覆盖 %d 个考试病变。同一批 %d 张留出图，首选正确从 %d 张增加到 %d 张，前三命中从 %d 张降至 %d 张。'
                '评测没有提供部位或图谱题签。样本较少，跨标本仍易混淆。</p>'
                '<p>大体选择 DINOv2 Base 与 Large 两种视觉特征，联合中文教材要点和近邻分数。锁定参数后将原大体验证图并回拟合。切片模型和自动分型沿用原版。'
                '已知器官时可在手动大体模式中选择部位。原题匹配单独显示，不计入正确率。</p>'
                '<p>以下 %d 项仅可在图谱中复习，模型不提供该大体类别的独立判断。%s。</p>')%(
                revision['added'],revision['diseases'],after['n'],before['correct'],after['correct'],
                round(before['top3']*before['n']),after['correct3'],len(revision['missing']),missing)
        self.setHtml("""
        <style>body{font-size:15px;color:#1e2c49;}h2,h3{color:#444da5;}td{padding:6px 12px;}a{color:#5056b5;}</style>
        <h2>本地数据与评测</h2>
        <p>图谱收录 %d 类、%d 张本地图片。内容按教材整理，供期末复习。资料中存疑的图保留题名并注明需核对，未作可靠训练标签。</p>
        <p>模型支持 %d 个镜下类别（含正常对照）和 %d 个大体类别。大体中 %d 类只有一组训练来源，仅适合相似图检索。待核对图片不作为可靠训练依据。</p>
        <h3>留出结果</h3>
        <table cellspacing="1" bgcolor="#f4f5fd"><tr bgcolor="#e1e6fa"><td>任务</td><td>测试类别数</td><td>首选正确</td><td>首选命中率</td><td>前三命中率</td></tr>%s</table>
        %s
        <p>%s 正常只指图中所选区域形态正常，不能排除病变。结果是候选排序，不能用于临床诊断。</p>
        <p>首次跨来源测试中，HiESD 的 10 张胃腺癌缩略图首选均未命中。补充不同患者训练图后在同一批测试图上复测，不能代表全新来源的准确率。</p>
        <p>结肠局部图采用本次复核后补充了 NCT 训练图的版本。来源与计数详见随附评测报告。</p>
        <p>除类型识别一项外，评测预先指定大体或切片。全景与多视野两行来自相同病例，分别计分。测试集不代表所有病变，尤其是仅有一组来源的类别。课程图可能来自同一教学玻片，仍可能存在细小圈画。不同器官、倍率和染色会影响识别。</p>
        <h3>图文模型与依据</h3>
        <p>镜下识别使用 Lunit DINO 病理编码器与 DINOv2-S 共同提取全图及局部特征。使用中文 CLIP 编码病名和书中形态要点，训练图像分类及图文对齐映射。模型缺失时停用识别，不生成模拟结果。</p>
        <p>《病理学》第 10 版 · 卡片页码采用纸书页码。少数项目仅有教材通用描述。分点供记忆，课程评分以老师要求为准。</p>
        <h3>来源与使用</h3>
        <p>仅供个人非商业课程复习，图片始终在本机处理。未获许可请勿分发课程资料、程序包或训练图像。</p>
        <p>技术与数据来自 <a href="https://github.com/lunit-io/benchmark-ssl-pathology">Lunit</a>、
        <a href="https://huggingface.co/facebook/dinov2-small">Meta</a>、
        <a href="https://huggingface.co/OFA-Sys/chinese-clip-vit-base-patch16">Chinese-CLIP</a>、
        <a href="https://www.proteinatlas.org/learn/dictionary/normal">Human Protein Atlas</a>、
        <a href="https://portal.gdc.cancer.gov/">TCGA Research Network / GDC</a>、
        <a href="https://doi.org/10.6084/m9.figshare.28919840.v1">HiESD</a>、<a href="https://zenodo.org/records/1214456">NCT-CRC / CRC-VAL</a>、Wikimedia Commons 及其他开放素材。逐图署名与许可见 models/study 下的来源清单。</p>
        <p>部分训练素材来自美国 CDC 公共卫生图片库（PHIL），可在官网免费获取。引用不代表 CDC、ATSDR、HHS 或美国政府对本软件的认可或推荐。</p>
        """%(len(w.atlas.by),len(w.rows),micro['classes'],gross['classes'],gross['single_group'],stats_html,update,normal_note))

class Workspace(QWidget):
    light=False
    def paintEvent(self,e):
        if self.light:
            p=QPainter(self);p.fillRect(self.rect(),QColor(243,245,252,243));p.end()

class NightFrame(QWidget):
    """Use the still far sky behind reading panels. Never tint the image viewport."""
    def __init__(self):
        super().__init__()
        self.sky=QPixmap(850,500);self.sky.fill(QColor('#06091b'))
        p=QPainter(self.sky)
        for x,y in [(13,16),(57,72),(114,107),(187,212),(42,381),(502,111),(674,148),(408,326)]:
            p.setPen(QColor('#91a7d8'));p.drawPoint(x,y)
        p.end()
    def paintEvent(self,event):
        p=QPainter(self)
        p.drawPixmap(self.rect(),self.sky)
        p.fillRect(self.rect(),QColor(10,17,49,55))
        p.end()

class Window(QMainWindow):
    def __init__(self,persist=True,free=False):
        super().__init__()
        self.free=free
        self.rows=[] if free else load(BUNDLE/'atlas.json')
        self.book={} if free else load(BUNDLE/'book.json')
        self.engine=None;self.active_job=None;self.reveal=None
        self.resize(1340,832);self.setMinimumSize(1020,650)
        self.sound=SoundBank(self,persist)
        self.setWindowTitle(f'{NAME}  |  {CHINESE_NAME}    {VERSION}' + (' 免费版' if free else ' 本地版'))
        self.setWindowIcon(QIcon(star_icon(64)))
        shell=NightFrame();shell.setObjectName('shell')
        self.setCentralWidget(shell);outer=layout(shell,0,0)
        nav=QFrame();nav.setObjectName('nav');line=QHBoxLayout(nav)
        line.setContentsMargins(22,12,20,12);line.setSpacing(7)
        logo=QLabel();logo.setPixmap(star_icon(38))
        line.addWidget(logo);line.addWidget(label(NAME,19,'white',True));line.addSpacing(15)
        self.start_button=button('✦  返回星图',lambda:self.switch(5),'tab')
        self.start_button.setCheckable(True);line.addWidget(self.start_button)
        self.buttons=[]
        titles=['大体标本','病理切片']+(['单图浏览','双图对照','使用指南'] if free else ['图像识别','批量识别','数据与评测'])
        for i,text in enumerate(titles):
            b=button(text,lambda checked,i=i:self.switch(i),'tab');b.setCheckable(True);line.addWidget(b);self.buttons.append(b)
        line.addStretch()
        self.sound_button=SoundButton(self.sound)
        line.addWidget(self.sound_button)
        self.nav=nav;outer.addWidget(nav);center=Workspace();v=layout(center,16,8);self.central_box=v
        self.center=center
        if free:
            from free_pages import LocalAlbum,PhotoDesk,Guide
            self.gross=LocalAlbum('gross');self.micro=LocalAlbum('micro')
            self.single=PhotoDesk();self.batch=PhotoDesk(double=True)
            info=Guide()
        else:
            self.atlas=AtlasIndex(self);self.single=Recognize(self);self.batch=Recognize(self,True)
            self.gross=self.atlas.pages['gross'];self.micro=self.atlas.pages['micro']
            info=Report(self)
        self.stack=QStackedWidget()
        for page in (self.gross,self.micro,self.single,self.batch,info):self.stack.addWidget(page)
        self.home=StudyHome(self,persist and not free)
        self.stack.addWidget(self.home)
        v.addWidget(self.stack,1)
        self.foot=QWidget()
        self.notice=label('仅供病理学课程复习，不能用于临床诊断。',12,'#e8edff')
        self.local=label('免费版 · 仅在本机浏览，不含识别模型' if free else '图谱与识别均在本机运行',12,'#e8edff')
        footer=row(self.notice,None,self.local)
        footer.setContentsMargins(0,0,0,0);self.foot.setLayout(footer);v.addWidget(self.foot)
        outer.addWidget(center,1);self.switch(5)
        self.ripple=TapRipple(self)
        QShortcut(QKeySequence('Ctrl+M'),self,activated=self.sound.toggle)
        QShortcut(QKeySequence("Alt+Home"),self,activated=lambda:self.switch(5))
    def switch(self,i):
        old=self.stack.currentWidget()
        self.nav.setVisible(i!=5);self.foot.setVisible(i!=5)
        self.center.light=i in (2,3);self.center.update()
        for f in (self.notice,self.local):f.setStyleSheet('font-size:12px;background:transparent;color:'+('#3c4872' if i in (2,3) else '#eef3ff'))
        self.central_box.setContentsMargins(*((0,0,0,0) if i==5 else (16,16,16,14)))
        self.stack.setCurrentIndex(i)
        if old is not self.stack.currentWidget() and isinstance(old,Atlas):
            old.leave_preview()
        self.start_button.setChecked(i==5)
        if i==5:
            self.home.refresh()
            if old is not self.home and hasattr(self,'ripple'):
                if self.home.scene.motion:self.home.returned=self.home.scene.elapsed
                self.sound.play('home' if self.home.scene.motion else 'tab')
        elif not self.free and i in (0,1):self.home.remember(self.stack.currentWidget())
        for j,b in enumerate(self.buttons):b.setChecked(j==i)
    def closeEvent(self,event):
        if self.active_job and self.active_job.isRunning():
            self.active_job.requestInterruption();event.ignore()
            self.active_job.finished.connect(self.close)
        else:
            self.sound.stop()
            event.accept()
def main(free=False):
    if not free:
        free='--free' in sys.argv or not all((BUNDLE/f).is_file() for f in ('atlas.json','book.json'))
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling,True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps,True)
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(CSS)
    app.setApplicationName(NAME + ('Free' if free else ''))
    app.setApplicationDisplayName(NAME)
    app.setApplicationVersion(VERSION)
    if '--smoke' not in sys.argv:
        import_settings(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation), free)
    win=Window(persist='--smoke' not in sys.argv,free=free)
    if '--smoke' in sys.argv:win.setAttribute(Qt.WA_DontShowOnScreen,True)
    win.show()
    if '--smoke' in sys.argv:
        def check_home():
            if '--verify-ui' in sys.argv:
                import json
                path=Path(sys.executable).parent if getattr(sys,'frozen',False) else ROOT/'work'
                path.mkdir(exist_ok=True,parents=True)
                result=dict(free=win.free,title=win.windowTitle(),version=app.applicationVersion(),renderer=win.home.renderer,shader=bool(win.home.scene.program),
                    home=win.stack.currentWidget() is win.home,pages=[])
                result['ready_sounds']=win.sound.ready()
                cues=[]
                win.sound.triggered.connect(cues.append)
                win.grab().save(str(path/'study_map.png'))
                if win.home.scene.motion:win.home.motion.click()
                result['spiral']=bool(win.home.scene.spiral)
                tap=win.sound.effects.get('tap')
                result['muted_playback']=bool(tap and tap.isMuted() and tap.isPlaying() and cues==['tap'])
                win.home.sound_button.click()
                result['mute_stopped']=not win.sound.enabled and not any(
                    effect.isPlaying() for effect in win.sound.effects.values())
                for t in win.home.stars:
                    t.click();result['pages'].append(win.stack.currentIndex())
                    win.start_button.click()
                result['quiet_routes']=cues==['tap']
                (path/'ui_check.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
            app.quit()
        QTimer.singleShot(1100,check_home)
    return app.exec_()
if __name__=='__main__':sys.exit(main())
