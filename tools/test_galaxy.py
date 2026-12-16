"""Exercise actual Qt/OpenGL draws, transition timing, overlay and page routing."""
import os,sys,time,json,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from study_app import *
from PyQt5.QtTest import QTest
import numpy as np
sys.excepthook=lambda t,e,b:(traceback.print_exception(t,e,b),os._exit(3))
app=QApplication([]);app.setStyle('Fusion');app.setStyleSheet(CSS)
win=Window(False);win.setAttribute(Qt.WA_DontShowOnScreen,True)
home=win.home;scene=home.scene
frames=[]
original=scene.render_field
def frame(*args):
    t=time.perf_counter()
    original(*args)
    frames.append([t,time.perf_counter()-t])
scene.render_field=frame
win.show()
out=ROOT/'runs/gross_v21'
def snap(k):
    assert win.grab().save(str(out/('galaxy_'+k+'.png')))
def spin(ms):
    end=time.perf_counter()+ms/1000.
    while time.perf_counter()<end:
        app.processEvents();time.sleep(.001)
spin(450)
print('device',home.renderer,'spiral',bool(scene.spiral),'err',getattr(scene,'error',None),flush=True)
measure=[]
for w,h in [(1340,832),(1920,1080)]:
    win.resize(w,h);spin(450);frames.clear();spin(2300)
    ft=np.array(frames)
    print('frames',len(ft),flush=True)
    if len(ft)>4:
        t=np.diff(ft[:,0])*1000
        metric=dict(size=[w,h],fps=round(1000/t.mean(),1),frame_median_ms=round(float(np.median(t)),2),
                  frame_p95_ms=round(float(np.percentile(t,95)),2),paint_median_ms=round(float(np.median(ft[:,1])*1000),2))
        measure.append(metric);print(metric,flush=True)
win.resize(1340,832);spin(265);snap('home')
t0=time.monotonic();QTest.mouseClick(home.stars[0],Qt.LeftButton)
assert home.flight==0
spin(165);snap('flight');spin(75);snap('core')
deadline=time.monotonic()+5
while win.reveal is None and time.monotonic()<deadline:spin(7)
assert win.reveal is not None
spin(150);snap('reveal')
while win.reveal is not None and time.monotonic()<deadline:spin(9)
assert win.stack.currentWidget() is win.gross and win.reveal is None and not scene.timer.isActive()
transition=round(time.monotonic()-t0,3)
print('transition',transition,flush=True)
win.start_button.click();spin(100)
times=[]
for i,star in enumerate(home.stars):
    if i==0:continue
    start=time.perf_counter()
    QTest.mouseClick(star,Qt.LeftButton)
    assert home.flight==i
    t=time.monotonic()+5
    while (win.reveal is not None or home.flight is not None) and time.monotonic()<t:spin(10)
    assert win.reveal is None and win.stack.currentIndex()==(i if i<5 else i-5)
    times.append(round(time.perf_counter()-start,3))
    if i>=5:assert win.stack.currentWidget().blind
    assert not scene.timer.isActive()
    win.start_button.click();spin(100)
print('all routes ok',times,flush=True)
result=dict(device=home.renderer,shader=bool(scene.program),spiral=bool(scene.spiral),motion_routes=7,with_screenshot_seconds=transition,transition_seconds=times,measurement='Hidden Qt window, timed render_field calls, not display scanout',measure=measure)
(out/('galaxy_benchmark' + ('' if result['spiral'] else '_software')+'.json')).write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
win.close()
