"""Fit regularized visual and image-to-text heads on immutable group splits.
The test groups are never used for fitting, thresholding, or choosing weights.
"""
import os
os.environ['OPENBLAS_NUM_THREADS']='3'
os.environ['MKL_NUM_THREADS']='3'
import csv,json,hashlib,random,itertools,shutil
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
from PIL import Image
from encode_study import ROOT, BUNDLE, CACHE, key, sources, load, save
from study_engine import combine, ranking, norm
OUT=ROOT/'runs/study'
MAN=ROOT/'data/manifests'
NORMAL=dict(name='正常组织形态（对照）',chapter='正常组织学对照',aliases=['正常'],
    micro=['当前视野更接近正常组织参考图。'],micro_pages='',micro_note='正常对照来自公开组织学图谱。局部像正常不等于整张切片正常。',
    gross=[],gross_pages='',gross_note='')
def build_data():
    rows=[];seen={}; pixels=[];rejected=[]
    for r in load(CACHE/'encoded.json'):
        r['group']=r['origin']+'-'+str(r['group'])
        if ('HiESD' in r['source'] and r['origin']=='external') or r['origin']=='colon':r['split']='external_test'
        elif not r['train'] or '需核对' in r.get('note',''):continue
        k=key(r)
        if k in seen:
            if seen[k]['id']!=r['id']:raise ValueError('identical data with conflicting labels')
            rejected.append(dict(path=r['path'],duplicate=seen[k]['path']))
            continue
        if not book[r['id']][r['kind']]:
            rejected.append(dict(path=r['path'],reason='教材缺该类型依据'))
            continue
        with Image.open(ROOT/r.get('train_path',r['path'])) as im:
            small=np.asarray(im.convert('L').resize((32,32)),np.float32).flatten()
        pixels.append(norm(small-small.mean()))
        r['key']=k; seen[k]=r
        rows.append(r)
    p=np.stack(pixels)
    matrix=p@p.T
    drop=set()
    for i,j in zip(*np.where(np.triu(matrix,1)>.965)):
        if i in drop:continue
        a,b=rows[i],rows[j]
        if a['id']!=b['id']:
            drop.add(i);drop.add(j)
            rejected.append(dict(path=a['path'],conflict=b['path']))
        else:
            drop.add(j);rejected.append(dict(path=b['path'],similar=a['path']))
    rows=[r for i,r in enumerate(rows) if i not in drop]
    save(rejected,OUT/'duplicates.json')
    return rows

def split(rows):
    # Select 2 validation and 2 test photographers solely from label counts.
    photos=[r for r in rows if r['origin']=='photos']
    groups=sorted({r['group'] for r in photos})
    ids=sorted({r['id'] for r in photos})
    a=np.zeros((len(groups),len(ids)))
    for r in photos:a[groups.index(r['group']),ids.index(r['id'])]+=1
    n=a.sum(0)
    opts=[]
    for val in itertools.combinations(range(len(groups)),2):
        v=a[list(val)].sum(0)
        for test in itertools.combinations(sorted(set(range(len(groups)))-set(val)),2):
            t=a[list(test)].sum(0)
            loss=100*((n-v-t)==0).sum()+np.abs(v/n-.15).sum()+np.abs(t/n-.15).sum()
            loss+=.4*((v==0).sum()+(t==0).sum())+abs(t.sum()-n.sum()*.16)*.05+abs(v.sum()-n.sum()*.16)*.05
            opts.append((loss,val,test))
    _,val,test=min(opts)
    for r in photos:
        i=groups.index(r['group'])
        r['split']='val' if i in val else 'test' if i in test else 'train'
    rest=defaultdict(set)
    for r in rows:
        if r['origin'] in ('esd','nct'):r['split']='train'
        if 'split' not in r:
            rest[(r['origin'],r['kind'],r['id'])].add(r['group'])
    lookup={}
    # Singletons stay in training. Two sources allow only one held-out example.
    for k,gs in sorted(rest.items()):
        rng=random.Random('v2/'+str(k))
        ordered=sorted(gs);rng.shuffle(ordered)
        n=len(gs);v=t=0
        if n>=3:v=t=max(1,round(n*.16))
        elif n==2:
            if rng.random()<.42:v=1
            else:t=1
        for i,g in enumerate(ordered):
            sp='test' if i<t else 'val' if i<t+v else 'train'
            if g in lookup and sp!=lookup[g]:lookup[g]='train'
            else:lookup[g]=sp
    for r in rows:
        if 'split' not in r:r['split']=lookup[r['group']]
    # Ensure each test class has training support. Never split the same group.
    trained={(r['kind'],r['id']) for r in rows if r['split']=='train'}
    for r in rows:
        if (r['kind'],r['id']) not in trained and r['split']!='external_test':
            for a in rows:
                if a['group']==r['group']:a['split']='train'
            trained.add((r['kind'],r['id']))
    esd=[(r['group'].split('-',1)[1],r['split']) for r in rows if 'HiESD' in r['source']]
    assert not ({k for k,s in esd if s=='train'} & {k for k,s in esd if s=='external_test'})
    assert all(len({r['split'] for r in rows if r['group']==g})==1 for g in {r['group'] for r in rows})
    return rows

from functools import lru_cache
@lru_cache(None)
def getfeat(m,k):
    return np.load(CACHE/m/(k+'.npy'))
def feat(row,model='dual',bag=False):
    names=['lunit','dinov2'] if model=='dual' else [model]
    return np.concatenate([getfeat(m,row['key'])[int(bag)] for m in names])
def metrics(y,order):
    correct=[a==b[0] for a,b in zip(y,order)]
    recalls=[np.mean([v for v,k in zip(correct,y) if k==c]) for c in sorted(set(y))]
    return dict(n=len(y),classes=len(set(y)),correct=sum(map(int,correct)),top1=round(float(np.mean(correct)),4),
                top3=round(float(np.mean([a in b[:3] for a,b in zip(y,order)])),4),
                macro_recall=round(float(np.mean(recalls)),4))
def fit(rows,kind,model='dual',tune=True,gain=None):
    def label(r):return r['kind'] if kind=='router' else r['id']
    train=[r for r in rows if r['split']=='train']
    val=[r for r in rows if r['split']=='val']
    cases=[(r,False) for r in train]+[(r,True) for r in train if r.get('patches')]
    labels=np.array([label(r) for r,b in cases])
    ids,idx,counts=np.unique(labels,return_inverse=True,return_counts=True)
    idx=idx.flatten()
    anchors=np.stack([zh[kind+'/'+k] for k in ids])
    anchors=norm(anchors-anchors.mean(0))
    x=np.stack([feat(r,model,b) for r,b in cases])
    center=x.reshape(len(x),-1,2,768).mean(0)
    if gain is None:gain=np.ones(center.shape[:2],np.float32)
    x=combine(x,center,gain)
    targets=np.eye(len(ids),dtype=np.float32)[idx]
    group_n=[len({r['group'] for r in train if label(r)==k}) for k in ids]
    # Solve ridge in dual form. W_image_to_text = coef @ anchors (same regularization).
    gram=x@x.T
    reg=(counts[idx]/np.median(counts))**.32
    reg*=np.array([1.5 if r.get('patches') else 1. for r,b in cases])
    coef=x.T@np.linalg.solve(gram+np.diag(.19*reg),targets)
    data=dict(center=center,gain=gain,ids=ids,labels=idx,memory=x,coef=coef.astype(np.float32),
              anchors=anchors,mix=np.array([.18,.6]),groups=np.array(group_n))
    if val and tune:
        vv=np.stack([feat(r,model) for r in val])
        y=[label(r) for r in val]
        results=[]
        for w,knn in itertools.product((.18,.35,.50),(.6,0.,1.25)):
            data['mix']=np.array([w,knn])
            order=ids[np.argsort(-ranking(data,vv),axis=1)]
            result=metrics(y,order)
            results.append((result['top1']*.5+result['macro_recall']*.4+result['top3']*.1,[w,knn]))
        data['mix']=np.array(max(results,key=lambda t:t[0])[1])
    return data

def evaluate(h,rows,title,model='dual',bag=False,router=False,record=True):
    if not rows:return {}
    y=[r['kind'] if router else r['id'] for r in rows]
    z=np.stack([feat(r,model,bag) for r in rows])
    scores=ranking(h,z)
    order=h['ids'][np.argsort(-scores,axis=1)]
    result=metrics(y,order)
    if record:
        for r,t,pred in zip(rows,y,order):
            traces.append(dict(task=title,path=r['path'],truth=t,prediction=pred[0],top3='|'.join(pred[:3])))
    if 'normal' in h['ids']:
        result['normal_n']=sum(k=='normal' for k in y)
        result['missed_normal']=sum(int(t=='normal' and p[0]!='normal') for t,p in zip(y,order))
        result['false_normal']=sum(int(t!='normal' and p[0]=='normal') for t,p in zip(y,order))
    return result

def run():
    rows=split(build_data())
    excluded=load(ROOT/'data/tcga/excluded.json')
    rows=[r for r in rows if r.get('uuid') not in excluded]
    save(rows,MAN/'study_split.json')
    stats={'splits':dict(Counter(r['split'] for r in rows)),'sources':{},'evaluation':{},'models':{},'comparison':{}}
    for origin in sorted(set(r['origin'] for r in rows)):
        stats['sources'][origin]=dict(Counter(r['split'] for r in rows if r['origin']==origin))
    print(stats['sources'],flush=True)
    for m in ('lunit','dinov2','clip'):
        # Concurrent reads amortize Windows file-open latency.
        from concurrent.futures import ThreadPoolExecutor
        keys=[r['key'] for r in rows if m!='clip' or r['origin']=='photos']
        with ThreadPoolExecutor(8) as pool:list(pool.map(lambda k:getfeat(m,k),keys))
    photos=[r for r in rows if r['origin']=='photos']
    for m in ('clip','lunit','dinov2','dual'):
        comp=fit(photos,'micro',m,tune=False)
        stats['comparison'][m]=evaluate(comp,[r for r in photos if r['split']=='val'],'cmp_'+m,m,record=False)
        print(m,stats['comparison'][m],flush=True)
    for kind in ['router','gross','micro']:
        rr=[r for r in rows if kind=='router' or r['kind']==kind]
        if kind=='gross':
            # Assess global vs. local cues and the value of a histology-specific branch
            # for specimen photographs on validation groups only.
            candidates=[]
            for weights in [[[1,1],[1,1]],[[.35,.35],[1,1]],[[0,0],[1,1]],
                            [[.35,.20],[1,.55]],[[0,0],[1,.45]],[[1,.45],[1,.45]]]:
                hh=fit(rr,kind,gain=np.array(weights,np.float32))
                v=evaluate(hh,[r for r in rr if r['split']=='val'],'gross_ablation',record=False)
                candidates.append((v['top1']*.5+v['macro_recall']*.4+v['top3']*.1,hh,v))
            h=max(candidates,key=lambda c:c[0])[1]
            stats['gross_validation']=[dict(gain=c[1]['gain'].tolist(),metrics=c[2]) for c in candidates]
        else:h=fit(rr,kind)
        np.savez_compressed(BUNDLE/(kind+'.npz'),**h)
        stats['models'][kind]=dict(classes=len(h['ids']),single_group=int((h['groups']==1).sum()),mix=h['mix'].tolist(),gain=h['gain'].tolist(),
                train=sum(r['split']=='train' for r in rr),groups=dict(zip(h['ids'].tolist(),h['groups'].tolist())))
        tests=[r for r in rr if r['split']=='test']
        v=[r for r in rr if r['split']=='val']
        tasks={kind+'_test':tests,kind+'_val':v}
        if kind=='micro':
            tasks.update(photos=[r for r in tests if r['origin']=='photos'],
                wsi_overview=[r for r in tests if r['origin']=='tcga'],
                wsi_bag=[r for r in tests if r['origin']=='tcga'],
                normal=[r for r in tests if r['id']=='normal'],
                hiesd=[r for r in rr if 'HiESD' in r['source'] and r['origin']=='external'],
                colon=[r for r in rr if r['origin']=='colon'])
        if kind!='router':tasks[kind+'_exam']=[r for r in tests if r['origin']=='exam']
        for title,subset in tasks.items():
            result=evaluate(h,subset,title,bag=title=='wsi_bag',router=kind=='router')
            stats['evaluation'][title]=result
            print(title,result,flush=True)
    save(stats,OUT/'report.json');save(stats,BUNDLE/'report.json')
    with (OUT/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(traces[0]))
        writer.writeheader();writer.writerows(traces)
    save(dict(book,normal=NORMAL),BUNDLE/'book.json')
    print('Finished',flush=True)
if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    traces=[]
    book=load(MAN/'book.json')
    book['normal']=NORMAL
    zh=dict(np.load(CACHE/'zh.npz'))
    run()
