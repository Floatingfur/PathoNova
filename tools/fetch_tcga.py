"""TCGA open diagnostic slides only. One overview + representative tissue views per case.
No label, macro or clinical report downloads. Case labels apply only at bag level.
"""
import math, requests, json, hashlib, io, random, threading, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/tcga'
BASE = 'https://api.gdc.cancer.gov/'
LABELS = {
    ('BRCA','Infiltrating duct carcinoma, NOS'):'invasive_breast_carcinoma',
    ('LIHC','Hepatocellular carcinoma, NOS'):'hepatocellular_carcinoma',
    ('THCA','Papillary adenocarcinoma, NOS'):'papillary_thyroid_carcinoma',
    ('ESCA','Squamous cell carcinoma, NOS'):'esophageal_squamous_cell_carcinoma',
    ('STAD','Adenocarcinoma, NOS'):'gastric_adenocarcinoma',
    ('COAD','Adenocarcinoma, NOS'):'colorectal_adenocarcinoma',
}
def candidates():
    p=OUT/'selection.json'
    if p.exists():
        return json.loads(p.read_text())
    query={'op':'and','content':[{'op':'in','content':{'field':k,'value':v}} for k,v in [
        ('access',['open']),('cases.project.project_id',['TCGA-'+i for i,d in LABELS]),
        ('experimental_strategy',['Diagnostic Slide']),('data_format',['SVS'])]]}
    data=requests.get(BASE+'files', params=dict(fields='file_name,access,file_size,cases.diagnoses.primary_diagnosis,cases.case_id,cases.project.project_id',filters=json.dumps(query),size=8000),timeout=60)
    data.raise_for_status()
    hits=sorted(data.json()['data']['hits'],key=lambda a:a['id'])
    random.Random(265).shuffle(hits)
    seen=set()
    selected={k:[] for k in LABELS.values()}
    for a in hits:
        if len(a['cases'])!=1 or a['access']!='open' or '-01Z-00-DX' not in a['file_name']:continue
        c=a['cases'][0]
        ds=set(d['primary_diagnosis'] for d in c.get('diagnoses',[]))
        if len(ds)!=1 or c['case_id'] in seen: continue
        proj=c['project']['project_id']
        diag=ds.pop()
        label=LABELS.get((proj[5:],diag))
        if not label or len(selected[label])>=42:continue
        selected[label].append(dict(id=label,kind='micro',project=proj,diagnosis=diag,access='open',
           source='TCGA',uuid=a['id'],group=c['case_id'],file=a['file_name'],url='https://portal.gdc.cancer.gov/files/'+a['id']))
        seen.add(c['case_id'])
    out=[a for row in zip(*selected.values()) for a in row]
    p.write_text(json.dumps(out,indent=2))
    return out

local=threading.local()
def fetch(row):
    uid=row['uuid']
    p=OUT/'records'/(uid+'.json')
    if p.exists():return json.loads(p.read_text())
    if not hasattr(local,'s'):
        local.s=requests.Session()
        local.s.mount('https://',HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1.5,status_forcelist=(429,500,502,503,504))))
    def get(path,**params):
        time.sleep(.16)
        r=local.s.get(BASE+'tile/'+path,params=params,timeout=22)
        r.raise_for_status()
        return r
    def tile(z,x,y):
        im=Image.open(io.BytesIO(get(uid,level=z,x=x,y=y).content)).convert('RGBA')
        rgb=Image.new('RGB',im.size,'white')
        rgb.paste(im,mask=im.getchannel('A'))
        return rgb.crop((int(x>0),int(y>0),min(im.width,512+int(x>0)),min(im.height,512+int(y>0))))
    def save(im,suffix):
        fn=OUT/'images'/(uid+suffix+'.jpg')
        im.save(fn,quality=94,subsampling=0)
        return fn.relative_to(ROOT).as_posix()
    try:
        meta=get('metadata/'+uid).json()
        w,h=int(meta['Width']),int(meta['Height'])
        top=math.ceil(math.log2(max(w,h)))
        assert int(meta['TileSize'])==512 and int(meta['Overlap'])==1 and 12<=top<=20
        scale=2**(top-10)
        size=(math.ceil(w/scale),math.ceil(h/scale))
        overview=Image.new('RGB',size,'white')
        for y in range(math.ceil(size[1]/512)):
            for x in range(math.ceil(size[0]/512)):
                view=tile(10,x,y)
                assert view.size==(min(512,size[0]-x*512),min(512,size[1]-y*512)),view.size
                overview.paste(view,(512*x,512*y))
        # Representative, spatially separated tissue tiles, never assigned separate diagnoses.
        a=np.asarray(overview,dtype='int16')
        mask=(a[:,:,0]-a[:,:,1]>10)&(a[:,:,2]-a[:,:,1]>4)&(a.mean(-1)>65)&(a.mean(-1)<237)
        z=top-1
        stride=512/2**(z-10)
        choices=[]
        for y in range(int(size[1]/stride)):
            for x in range(int(size[0]/stride)):
                xs,ys=round(x*stride),round(y*stride)
                tissue=mask[ys:ys+round(stride),xs:xs+round(stride)]
                if tissue.mean()<.52:continue
                q=a[ys:ys+round(stride),xs:xs+round(stride),1]
                choices.append((tissue.mean()+min(50,q.std())/180,x,y))
        if mask.mean()<.012:raise ValueError('insufficient tissue')
        patches=[]
        for score,x,y in sorted(choices,reverse=True):
            if len(patches)>=5:break
            if any(math.hypot(x-r['x'],y-r['y']) * stride < max(40,0.12*min(size)) for r in patches):continue
            im=tile(z,x,y)
            if min(im.size)<460 or np.asarray(im.convert('L')).std()<13:continue
            patches.append(dict(level=z,x=x,y=y,path=save(im,'_p'+str(len(patches)))))
        if len(patches)<3:raise ValueError('too few tissue tiles')
        out=dict(row,path=save(overview,'_overview'),patches=patches,dimensions=[w,h],level=10,train=True)
        p.write_text(json.dumps(out,indent=2))
        return out
    except Exception as e:
        print(uid,str(e)[:130],flush=True)
        return None
if __name__=='__main__':
    for sub in ('images','records'):(OUT/sub).mkdir(parents=True,exist_ok=True)
    out=[]
    with ThreadPoolExecutor(5) as pool:
        for i,r in enumerate(pool.map(fetch,candidates())):
            if r:out.append(r)
            if i%6==5:
                print(i+1,len(out),flush=True)
                (OUT/'tcga.json').write_text(json.dumps(out,indent=2))
    (OUT/'tcga.json').write_text(json.dumps(out,indent=2))
    print('OK',len(out))
