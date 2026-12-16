"""Verify data containment, source separation, book coverage, and real CPU predictions."""
from pathlib import Path
import sys,csv,json,hashlib
from collections import Counter,defaultdict
import numpy as np
from PIL import Image
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src'))
from study_engine import StudyEngine,ranking
from study_vision import BUNDLE,load,views,raster
def main():
    current=load(BUNDLE/'report.json').get('version')=='2.1'
    name='study_v21_split.json' if current else 'study_split.json'
    run=root/('runs/gross_v21' if current else 'runs/study')
    rows=load(root/'data/manifests'/name)
    atlas=load(BUNDLE/'atlas.json')
    book=load(BUNDLE/'book.json')
    report=load(BUNDLE/'report.json')
    assert len(rows)==sum(report['splits'].values())
    assert len(atlas)==967
    assert all(book[r['id']][r['kind']] and book[r['id']][r['kind']+'_pages'] for r in atlas)
    indexed=set();groups={};hiesd={}
    for r in rows:
        assert '需核对' not in r.get('note','')
        assert r['key'] not in indexed
        indexed.add(r['key'])
        assert groups.setdefault(r['group'],r['split'])==r['split']
        if 'HiESD' in r['source']:
            assert hiesd.setdefault(r['group'].split('-',1)[1],r['split'])==r['split']
        if r['origin']=='tcga':
            assert r['access']=='open' and len(r['patches'])>=3
        if r['origin']=='colon':assert r['split']=='external_test'
        paths=[r.get('train_path',r['path'])]+[p['path'] for p in r.get('patches',[])]
        digest=hashlib.sha256()
        for p in paths:
            f=root/p
            assert root in f.resolve().parents
            digest.update(hashlib.sha256(f.read_bytes()).digest())
        assert digest.hexdigest()==r['key'],r['path']
    for r in atlas:
        for suffix in ('','s','q') if r['quiz'] else ('','s'):
            with Image.open(BUNDLE/'atlas'/(suffix+str(r['i'])+'.jpg')) as im:im.verify()
    print('All hashes and splits OK',len(rows),'samples',len(groups),'groups',flush=True)
    if current:
        fixed=load(run/'base/study_split.json')
        assert rows[:len(fixed)]==fixed
        role=report.get('refit',{})
        if role:
            assert set(role['keys'])=={r['key'] for r in rows if r['kind']=='gross' and r['split'] in ('train','val')}
        for fn in ('router.npz','micro.npz','lunit.onnx','dinov2.onnx','atlas.json','book.json'):
            h=hashlib.sha256((BUNDLE/fn).read_bytes()).hexdigest()
            assert h.upper() in (run/'base/hashes.txt').read_text()
    engine=StudyEngine()
    r=next(r for r in atlas if r['kind']=='gross' and r['split']=='train' and r['id']=='liver_steatosis')
    assert engine.local_match(raster(BUNDLE/'atlas'/(str(r['i'])+'.jpg')))['index']==r['i']
    for a in atlas:
        if a['kind']=='gross' and '需核对' in a['note']:
            assert not engine.local_match(raster(BUNDLE/'atlas'/(str(a['i'])+'.jpg')))
    try:engine.predict(Image.new('RGB',(640,480),'white'))
    except ValueError:pass
    else:raise AssertionError('Accepted empty image')
    traces={(r['task'],r['path']):r['prediction'] for r in csv.DictReader((run/'predictions.csv').open(encoding='utf-8-sig'))}
    count=Counter();errors=[]
    for r in rows:
        if r['split'] not in ('test','external_test'):continue
        if '--holdout' in sys.argv:
            if r['split']!='test':continue
        elif count[r['origin']]>=5 and '--all' not in sys.argv:continue
        p=r['path'];im=raster(root/r.get('train_path',p))
        for task,patches in [(r['kind']+'_test' if r['split']=='test' else 'colon' if r['origin']=='colon' else 'hiesd',None)]+([('wsi_bag',[raster(root/a['path']) for a in r['patches']])] if r.get('patches') else []):
            z=engine.embed(views(im,patches))[None]
            h=engine.heads[r['kind']]
            if current and r['kind']=='gross':
                result=engine.gross_rank(im,z)[0]
            else:result=ranking(h,z)
            out=str(h['ids'][result[0].argmax()])
            if out!=traces[task,p]:errors.append([p,task,out,traces[task,p]])
        count[r['origin']]+=1
        if sum(count.values())%10==0:print('tested',count,flush=True)
    print('CPU vs GPU ranks',count,errors,flush=True)
    out=dict(verified=len(rows),groups=len(groups),atlas=len(atlas),checked_cpu=dict(count),rank_mismatch=errors)
    (run/'checks.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    assert len(errors)<=.02*sum(count.values())
if __name__=='__main__':main()
