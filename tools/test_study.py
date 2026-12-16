"""Off-screen acceptance tests of the real Qt screens and CPU inference."""
import sys,os,time,json
from unittest.mock import patch
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='windows'
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from study_app import *
from PyQt5.QtTest import QTest
from study_vision import load
def snap(name):
    app.processEvents();QTest.qWait(150)
    win.grab().save(str(ROOT/('work/study_'+name+'.png')))
def wait():
    start=time.time()
    while win.active_job and time.time()-start<100:QTest.qWait(60)
    assert win.active_job is None
if __name__=='__main__':
    app=QApplication([]);app.setStyle('Fusion');app.setStyleSheet(CSS)
    win=Window(persist=False);win.setAttribute(Qt.WA_DontShowOnScreen,True);win.show()
    a,m=win.gross,win.micro
    print('catalog',len(win.atlas.by),len(win.rows),flush=True)
    assert win.stack.currentWidget() is win.home
    snap('start')
    print('OpenGL',win.home.renderer,'shader',bool(win.home.scene.program),getattr(win.home.scene,'error',''),flush=True)
    assert not win.nav.isVisible()
    win.home.motion.click()
    for i,t in enumerate(win.home.stars):
        QTest.mouseClick(t,Qt.LeftButton)
        assert win.stack.currentIndex()==(i if i<5 else i-5)
        if i>=5:
            page=win.stack.currentWidget()
            assert page.blind
            page.toggle()
        assert win.nav.isVisible() and not win.home.scene.timer.isActive()
        win.start_button.click();app.processEvents()
    win.home.history=[];win.home.refresh();win.home.motion.click()
    win.switch(2)
    win.single.mode.setCurrentIndex(win.single.mode.findData('gross'));snap('gross_pick')
    assert win.single.site.isVisible() and win.single.site.count()>10
    win.single.mode.setCurrentIndex(0)
    win.switch(3);win.batch.mode.setCurrentIndex(win.batch.mode.findData('gross'))
    win.resize(1020,650);snap('batch_small')
    win.batch.mode.setCurrentIndex(0)
    win.start_button.click()
    assert win.stack.currentWidget() is win.home
    win.resize(1020,650);snap('start_small');win.resize(1340,832)
    win.home.fast=True;win.home.resume.click()
    assert win.stack.currentWidget() is a
    assert [b.text() for b in win.buttons][:2]==['大体标本','病理切片']
    assert all((BUNDLE/'atlas'/(str(r['i'])+'.jpg')).is_file() for r in win.rows)
    snap('home')
    for page in (a,m):
        assert set(page.by)=={r['id'] for r in win.rows if r['kind']==page.kind}
        assert {page.chapter.itemText(i) for i in range(1,page.chapter.count())}=={win.book[k]['chapter'] for k in page.by}
        for i in range(page.filter.count()):
            page.filter.setCurrentIndex(i)
            assert page.filtered and all(r['kind']==page.kind for r in page.current)
            if page.filter.currentData()=='verify':assert not page.quiz.isEnabled()
        page.reset_filter()
    m.search.setText('肝细胞癌');assert m.active=='hepatocellular_carcinoma'
    m.move(1);m.toggle();prior=m.selection()
    a.search.setText('胃溃疡')
    assert a.active=='chronic_gastric_ulcer'
    a.move(1);start=a.selection()
    assert a.pair.isEnabled()
    a.pair.click()
    assert win.stack.currentWidget() is m and m.active==a.active
    m.move(1);snap('ulcer')
    m.pair.click()
    assert win.stack.currentWidget() is a and a.selection()==start
    assert m.selection()==prior
    win.buttons[1].click();assert m.blind and not m.pair.isVisible()
    m.toggle();assert not m.pair.isEnabled() and m.pair_hint.text()
    m.search.setText('甲状腺乳头状癌');assert not m.pair.isEnabled()
    m.reset_filter();m.random_test();assert m.blind and m.kind=='micro'
    win.buttons[0].click()
    a.toggle();assert a.blind
    a.toggle();a.reset_filter()
    a.chapter.setCurrentIndex(a.chapter.findText('第十一章 消化系统疾病'))
    a.filter.setCurrentIndex(1);a.random_test();assert a.blind and a.kind=='gross';snap('test')
    a.toggle();a.search.setText('noexample');assert a.active is None
    assert not a.quiz.isEnabled() and not a.reveal.isEnabled()
    a.reset_filter();win.atlas.jump('portal_cirrhosis','gross')
    assert a.active=='portal_cirrhosis'
    win.resize(1020,650);snap('small')
    assert win.width()==1020 and win.height()==650
    win.atlas.jump('medullary_thyroid_carcinoma','gross')
    assert not a.pair.isEnabled() and a.pair_hint.text()
    snap('unpaired')
    win.resize(1340,832);win.switch(4);snap('report')
    if '--quick' in sys.argv:sys.exit()
    rows=load(ROOT/'data/manifests/study_split.json')
    inputs=[]
    for origin,kind in [('exam','gross'),('photos','micro'),('normal','micro'),('tcga','micro')]:
        r=next(r for r in rows if r['origin']==origin and r['kind']==kind and r['split']=='test')
        inputs.append(str(ROOT/r.get('train_path',r['path'])))
    win.switch(2);win.single.start(inputs[:1]);wait()
    print('single',win.single.status.text(),flush=True)
    assert 'error' not in win.single.results[0],win.single.results[0]
    snap('single')
    assert win.single.results[0]['match']['id']=='hydrocephalus'
    assert win.single.choices.currentRow()==-1
    assert win.single.lookup.text()=='核对课程原图'
    win.single.lookup.click()
    assert win.gross.active=='hydrocephalus'
    win.switch(2)
    win.single.choices.setCurrentRow(0)
    app.processEvents()
    assert win.single.lookup.text()=='对照本地考试图'
    html_out=ROOT/'work/sample_recognition21.html'
    with patch.object(QFileDialog,'getSaveFileName',return_value=(str(html_out),'HTML')):
        win.single.save()
    assert '课程原图匹配 · 脑积水' in html_out.read_text(encoding='utf8')
    win.single.start(inputs[1:2]);wait()
    assert 'error' not in win.single.results[0]
    snap('micro')
    win.switch(3);win.batch.start(inputs+['nonexistent.png']);wait()
    assert len(win.batch.results)==5 and 'error' in win.batch.results[4]
    for i in range(4):
        d=win.batch.results[i];print('batch',d.get('kind'),d.get('top',[d])[0],flush=True)
        assert 'error' not in d,d
    snap('batch')
    assert '脑积水' in win.batch.table.item(0,2).text()
    csv_out=ROOT/'work/sample_batch21.csv'
    with patch.object(QFileDialog,'getSaveFileName',return_value=(str(csv_out),'CSV')):
        win.batch.save()
    with csv_out.open(encoding='utf-8-sig') as f:csvrows=list(csv.reader(f))
    assert all(len(a)==7 for a in csvrows) and '脑积水' in csvrows[1][2]
    win.batch.table.cellDoubleClicked.emit(0,0);wait()
    assert win.stack.currentWidget() is win.single and win.single.paths==inputs[:1]
    assert 'error' not in win.single.results[0]
    for page in (m,a):
        r=next(r for r in page.rows if r['id']=='liver_steatosis' and r['split']!='study')
        fn=BUNDLE/'atlas'/('%d.jpg'%r['i'])
        win.switch(2)
        # Simulate the clipboard source without reading or changing the user's clipboard.
        with patch.object(QApplication,'clipboard') as clipboard:
            clipboard.return_value.mimeData.return_value=None
            clipboard.return_value.image.return_value=QImage(str(fn))
            app.setActiveWindow(win);win.single.setFocus();app.processEvents()
            QTest.keyClick(win.single,Qt.Key_V,Qt.ControlModifier);wait()
        assert isinstance(win.single.paths[0],Image.Image),'Ctrl+V did not paste'
        ref=win.single.results[0]['match']
        assert ref and ref['index']==r['i']
        win.single.same.click()
        assert win.stack.currentWidget() is page
        assert page.current[page.thumbs.currentRow()]['i']==r['i']
    win.start_button.click()
    assert win.home.history
    last=win.home.history[-1]
    win.home.fast=True;win.home.resume.click()
    page=win.stack.currentWidget()
    assert page.current[page.thumbs.currentRow()]['i']==last
    for i in (0,1):
        win.switch(5);win.home.quiz(i)
        assert win.stack.currentIndex()==i and win.stack.currentWidget().blind
    win.close();app.processEvents();print('OK')
