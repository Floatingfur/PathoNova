"""Verify the actual packaged executable without showing windows or writing study progress."""
from pathlib import Path
import json,subprocess,shutil
from PIL import Image, ImageEnhance,ImageOps
root=Path(__file__).resolve().parents[1]
dest=root/'dist/PathoNova 2.2.1'
run=root/'runs/gross_v21'
def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def exe(*args):
    subprocess.run([str(dest/'PathoNova.exe')]+list(map(str,args)),cwd=dest,creationflags=subprocess.CREATE_NO_WINDOW,check=True,timeout=260)
for dll in ['QtMultimedia.pyd','Qt5/bin/Qt5Multimedia.dll','Qt5/plugins/audio/qtaudio_windows.dll',
            'Qt5/plugins/audio/qtaudio_wasapi.dll']:
    assert (dest/'PyQt5'/dll).is_file(),dll
exe('--smoke','--verify-ui')
for f in ['ui_check.json','study_map.png']:
    shutil.copy2(dest/f,run/f);(dest/f).unlink()
ui=read(run/'ui_check.json')
print(ui,flush=True)
assert not ui['free'] and ui['title'].startswith('PathoNova') and ui['version']=='2.2.1'
assert ui['home'] and ui['shader'] and ui['spiral'] and ui['pages']==[0,1,2,3,4,0,1]
assert ui['muted_playback'] and ui['mute_stopped'] and ui['quiet_routes']
assert set(ui['ready_sounds'])=={'star%d'%i for i in range(7)}|{'open','home','tab','tap'}
rows=read(dest/'models/study/atlas.json')
r=next(a for a in rows if a['kind']=='gross' and a['split']=='train' and a['id']=='liver_steatosis')
img=Image.open(dest/'models/study/atlas'/('%d.jpg'%r['i']))
w,h=img.size
crop=img.crop((int(.11*w),int(.12*h),int(.9*w),int(.88*h)))
shot=root/'work/study_clip_test.jpg'
ImageOps.expand(ImageEnhance.Brightness(crop).enhance(1.07),border=14,fill='#eeeef2').save(shot,quality=75)
g=next(x for x in read(root/'data/manifests/study_v21_split.json') if x['kind']=='gross' and x['split']=='test' and x['origin']=='exam')
exe('--selftest',root/g['path'],root/'work/wsi/demo.svs',shot)
out=read(dest/'study_selftest.json')
shutil.copy2(dest/'study_selftest.json',run/'packaged_test.json')
(dest/'study_selftest.json').unlink()
print(out['models'],[(t['kind'],t['top'][0]['name'],t.get('match'),t['elapsed']) for t in out['outputs']])
a,b,c=out['outputs']
assert a['kind']=='gross' and b['kind']=='micro' and b['tiles']==5 and b['top'][0]['id']=='hepatocellular_carcinoma'
assert c['match'] and c['match']['index']==r['i'] and c['match']['geometry']
