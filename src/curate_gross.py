"""Select eligible new gross examples. All pre-existing groups keep their roles."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import numpy as np
import hashlib,re,cv2
from encode_gross import OUT,CACHE,BUNDLE,ROOT,rows,save,load
from study_vision import norm, raster
from gross_lookup import GrossLookup
from gross_labels import SITE

def feats(r):
    with Image.open(ROOT/r['path']) as im:
        pix=np.array(im.convert('L').resize((32,32)),np.float32).ravel()
    x=np.load(CACHE/'gross_base'/(r['key']+'.npy'))
    return norm(pix-pix.mean()),norm(x[0,:768])
def pmcid(r):
    return set(re.findall(r'PMC[0-9]+',str(r.get('url',''))+r['group'],re.I))
def run():
    old,new=rows()
    allrows=old+new
    lookup=GrossLookup(BUNDLE)
    with ThreadPoolExecutor(4) as pool:
        px,dino=map(np.stack,zip(*pool.map(feats,allrows)))
    px=px@px.T
    cos=dino@dino.T
    keep=[];excluded=[];review=[]
    held=[r for r in old if r['split']!='train']
    for i,r in enumerate(new,len(old)):
        assert r['id'] in SITE
        p=ROOT/r['path']
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        assert not r.get('sha256') or r['sha256']==sha,p
        if 'sha256' not in r:r['sha256']=sha
        assert min(raster(p).size)>=90
        reasons=[]
        if any(t['group']==r['group'] or pmcid(r)&pmcid(t) or
               (r['id']==t['id'] and r['author']==t.get('author')) for t in held):
            reasons.append('与旧验证或测试图同来源组')
        for j,t in enumerate(allrows[:i]):
            if (r['key']==t['key'] or r['url']==t.get('url') or
                r.get('origin_sha1') and r.get('origin_sha1')==t.get('origin_sha1') or
                px[i,j]>.951 or cos[i,j]>.955):
                reasons.append('原始来源相同或近重复 '+t['path'])
            if cos[i,j]>.80 or px[i,j]>.83:
                review.append(dict(path=r['path'],vs=t['path'],pixels=float(px[i,j]),dino=float(cos[i,j])))
        match=lookup.find(raster(p))
        if match is not None:reasons.append('课程原图的几何匹配 '+str(match))
        if reasons:
            excluded.append(dict(path=r['path'],reason=reasons))
        else:keep.append(r)
    save(dict(candidates=len(new),accepted=len(keep),ids=len({r['id'] for r in keep}),excluded=excluded,similar=review),OUT/'audit.json')
    save(load(OUT/'base/study_split.json')+keep,ROOT/'data/manifests/study_v21_split.json')
    print(len(new),len(keep),len(review),Counter(r['origin'] for r in keep),excluded)
if __name__=='__main__':
    cv2.setNumThreads(3);cv2.setRNGSeed(322)
    run()
