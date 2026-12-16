"""v2.1. Keep v2's groups intact and tune only on validation. No atlas lookup."""
import os
os.environ['OPENBLAS_NUM_THREADS']='3'
os.environ['MKL_NUM_THREADS']='3'
import csv,json,sys,hashlib,shutil
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
from study_vision import ROOT, BUNDLE, load, norm, raster
from gross_v21 import blocks,transform,score_parts,rank_gross
from gross_labels import SITE
OUT=ROOT/'runs/gross_v21'
CACHE=ROOT/'work/feature_cache_v2'
MAN=ROOT/'data/manifests'
def save(x,path):
    path.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf8')
def readfeatures(rows,models=('base','biomed')):
    def data(k):return np.stack([np.load(CACHE/k/(r['key']+'.npy')) for r in rows])
    small=np.concatenate([data(n)[:,0] for n in ('lunit','dinov2')],1)
    return blocks(small,{k:data('gross_'+k) for k in models})
def select(x,idx):return {k:v[idx] for k,v in x.items()}
def evaluate(rows,ids,scores):
    y=np.array([r['id'] for r in rows])
    order=ids[np.argsort(-scores,axis=1)]
    rank=(order==y[:,None]).argmax(1)+1
    assert (order==y[:,None]).any(1).all()
    group=defaultdict(list)
    for r,i in zip(rows,rank):group[r['id']].append(i==1)
    return dict(n=len(rows),classes=len(group),correct=int((rank==1).sum()),top1=round(float((rank==1).mean()),4),
        correct3=int((rank<=3).sum()),top3=round(float((rank<=3).mean()),4),macro_recall=round(float(np.mean([np.mean(v) for v in group.values()])),4),
        mrr=round(float(np.mean(1/rank)),4))
def quality(m):
    return .40*m['top1']+.30*m['macro_recall']+.18*m['top3']+.12*m['mrr']
def weights(mix,levels=(.45,.35,.20),cls=.55):
    parts={}
    for name,w in mix.items():
        if name in ('lunit','dinov2'):
            parts[name+'0']=w*sum(levels[:2]);parts[name+'1']=w*levels[2]
        else:
            for i,s in enumerate(levels):
                for j,t in enumerate((cls,1-cls)):
                    parts[name+str(i)+str(j)]=w*s*t
    return {k:v for k,v in parts.items() if v>0}
def fit(train,x,w,reg=.24,ext=1.,power=.22):
    labels=np.array([r['id'] for r in train])
    ids,idx,counts=np.unique(labels,return_inverse=True,return_counts=True)
    idx=idx.flatten()
    zh=np.stack([ZH['gross/'+k] for k in ids])
    anchors=norm(zh-zh.mean(0))
    groups=[len({r['group'] for r in train if r['id']==k}) for k in ids]
    group_sizes=Counter((r['group'],r['id']) for r in train)
    precision=np.array([(1. if r['origin']=='exam' else ext)/group_sizes[(r['group'],r['id'])]**.5 for r in train],np.float32)
    h=dict(ids=ids,labels=idx,anchors=anchors,groups=np.array(groups),keys=np.array(list(w)),
           weights=np.array(list(w.values()),np.float32),models=np.array([k for k in ['base','biomed','large'] if any(name.startswith(k) for name in w)],str))
    if 'biomed' in h['models']:h['bioanchors']=np.stack([BIO[k] for k in ids])
    for k in w:h['mu_'+k]=np.average(x[k],axis=0,weights=precision)
    z=transform(h,x)
    gram=z@z.T
    penalty=np.diag(reg/precision)
    y=np.eye(len(ids),dtype=np.float32)[idx]/counts[idx,None]**power
    h.update(memory=z,dual=np.linalg.solve(gram+penalty,y).astype(np.float32))
    return h

ZH=dict(np.load(CACHE/'zh.npz'))
BIO=dict(np.load(CACHE/'biomed_text.npz'))

def dev(rows):
    d=[r for r in rows if r['split']=='train']
    val=[r for r in rows if r['split']=='val']
    data=readfeatures(d+val)
    x=select(data,slice(0,len(d)));v=select(data,slice(len(d),None))
    print(len(d),'train',len(val),'val')
    for k in data:
        h=fit(d,x,{k:1})
        ps,near=score_parts(h,v)
        if k=='biomed02':
            m=evaluate(val,h['ids'],ps[3])
            print('zero-shot',m)
        m=[evaluate(val,h['ids'],s) for s in ps[:3]]
        print(k,' '.join('%02d/%02d %.2f'%(a['correct'],a['correct3'],a['mrr']) for a in m))
    for mix in [{'base':1},{'biomed':1},{'dinov2':1},{'base':1,'biomed':1},{'lunit':1,'dinov2':1},{'base':1,'biomed':1,'dinov2':1,'lunit':1}]:
        h=fit(d,x,weights(mix))
        ps,_=score_parts(h,v)
        m=[evaluate(val,h['ids'],s) for s in [*ps[:3],ps[0]+ps[1]*.65+ps[2]*.60+ps[3]*.4]]
        print(mix,' '.join('%02d/%02d %.2f'%(a['correct'],a['correct3'],a['mrr']) for a in m))
if __name__=='__main__' and '--probe' in sys.argv:
    dev([r for r in load(OUT/'base/study_split.json') if r['kind']=='gross'])

def plans(large):
    enc=[{'base':1},{'base':.74,'dinov2':.16,'lunit':.10},
         {'base':.68,'biomed':.32},{'base':.55,'dinov2':.12,'lunit':.10,'biomed':.23}]
    if large:
        enc+=[{'large':1},{'large':.76,'dinov2':.16,'lunit':.08},
              {'large':.52,'base':.48},{'large':.70,'biomed':.30}]
    for mix in enc:
        # The public pictures include fresh resections and museum specimens, with a different color distribution.
        for lev,reg,scale,pwr in [((.45,.30,.25),.24,1.,.22),((.30,.25,.45),.4,.68,.12),
                                  ((.45,.35,.20),.28,.45,.05),((.30,.35,.35),.14,1.,.05)]:
            yield dict(encoders=mix,levels=lev,reg=reg,ext=scale,power=pwr)
def settings(params):
    w=weights(params['encoders'],params['levels'])
    return dict(w=w,reg=params['reg'],ext=params['ext'],power=params['power'])
def folds(data):
    # Split classes with multiple independent sources into two CV folds. Singletons stay in both.
    groups=defaultdict(set)
    for r in data:groups[r['id']].add(r['group'])
    labels={}
    for k,v in groups.items():
        if len(v)>1:
            for i,g in enumerate(sorted(v)):labels[g]=i%2
    for i in range(2):
        yield np.array([labels.get(r['group'])==i for r in data])
def combos(params):
    for mix in [[.75,.10,.15,0],[.50,.20,.30,0],[.40,.35,.25,0],[.45,.10,.45,0]]:
        yield np.array(mix,np.float32)
        if 'biomed' in params['encoders']:yield np.array([m*.86 for m in mix[:3]]+[.14],np.float32)

def tune(rows,large=False):
    train=[r for r in rows if r['split']=='train']
    val=[r for r in rows if r['split']=='val']
    models=['base','biomed']+(['large'] if large else [])
    data=readfeatures(train+val,models)
    x=select(data,slice(0,len(train)));v=select(data,slice(len(train),None))
    results=[]
    cases=[(train,x,val,v)]
    for mask in folds(train):
        d=[r for r,b in zip(train,mask) if not b]
        u=[r for r,b in zip(train,mask) if b]
        cases.append((d,select(x,~mask),u,select(x,mask)))
    for p in plans(large):
        parts=[]
        for d,t,u,s in cases:
            h=fit(d,t,**settings(p))
            ps,_=score_parts(h,s)
            parts.append(ps)
        for mix in combos(p):
            a,b,c=[np.sum(z*mix[:,None,None],axis=0) for z in parts]
            va=evaluate(val,h['ids'],a)
            cv=evaluate(cases[1][2]+cases[2][2],h['ids'],np.concatenate([b,c]))
            # CV includes cross-domain pairs. Penalize large and multiple encoders for CPU use.
            cost=.005*('large' in h['models'])+.006*(len(h['models'])>1)
            obj=.72*quality(va)+.28*quality(cv)-cost
            results.append(dict(objective=round(obj,6),validation=va,cv=cv,plan=p,mix=mix.tolist()))
    results.sort(key=lambda r:-r['objective'])
    save(results,OUT/'tuning.json')
    seen=set()
    for a in results:
        k=str(a['plan']['encoders'])
        if k not in seen:
            m=a['validation'];c=a['cv']
            print(k,a['objective'],'val',m['correct'],m['correct3'],'cv',c['correct'],c['correct3'],'/',c['n'])
            seen.add(k)
    best=results[0]
    print('selected',best,flush=True)
    head=fit(train,x,**settings(best['plan']))
    head['mix']=np.array(best['mix'],np.float32)
    np.savez_compressed(OUT/'gross.npz',**head)
    save(dict(selected=best,groups=[r['key'] for r in train]),OUT/'selection.json')
def getrows():
    return [r for r in load(MAN/'study_v21_split.json') if r['kind']=='gross']
if __name__=='__main__' and '--tune' in sys.argv:
    tune(getrows(),'--large' in sys.argv)

def finish():
    manifest=load(MAN/'study_v21_split.json')
    old=load(OUT/'base/study_split.json')
    assert manifest[:len(old)]==old
    new=manifest[len(old):]
    assert all(t['split']=='train' and t['kind']=='gross' for t in new)
    assert not {r['group'] for r in new} & {r['group'] for r in old if r['split']!='train'}
    assert len({r['key'] for r in manifest})==len(manifest)
    rows=getrows()
    train=[r for r in rows if r['split']=='train']
    selected=load(OUT/'selection.json')
    assert selected['groups']==[r['key'] for r in train]
    head=dict(np.load(OUT/'gross.npz',allow_pickle=False))
    stats=load(OUT/'base/report.json')
    data=stats['evaluation']
    stats['previous_gross']={k:v for k,v in data.items() if k.startswith('gross_')}
    traces=list(csv.DictReader((OUT/'base/predictions.csv').open(encoding='utf-8-sig')))
    keep=[a for a in traces if not a['task'].startswith('gross_')]
    test=[r for r in rows if r['split']=='test']
    val=[r for r in rows if r['split']=='val']
    d=readfeatures(test+val,head['models'])
    scores=rank_gross(head,d)[0]
    menu=head['ids']
    scoremap={r['key']:a for r,a in zip(test+val,scores)}
    stats['version']='2.1'
    stats['gross_validation']=load(OUT/'tuning.json')[:5]
    stats['gross_selection']=selected['selected']
    stats['splits']=dict(Counter(r['split'] for r in manifest))
    for k in sorted({x['origin'] for x in new}):
        stats['sources'][k]=dict(train=sum(a['origin']==k for a in new))
    stats['models']['gross']=dict(classes=len(menu),single_group=int((head['groups']==1).sum()),mix=head['mix'].tolist(),
        models=head['models'].tolist(),train=len(train),groups=dict(zip(menu.tolist(),head['groups'].tolist())))
    local={a['id'] for a in load(BUNDLE/'atlas.json') if a['kind']=='gross'}
    stats['gross_update']=dict(added=len(new),diseases=len({r['id'] for r in new}),missing=sorted(local-set(menu)),
        new_classes=sorted(set(menu)-{r['id'] for r in old if r['kind']=='gross' and r['split']=='train'}),
        license=dict(Counter(r['license'] for r in new)),audit=load(OUT/'audit.json'))
    for task,subset in [('gross_val',val),('gross_test',test),('gross_exam',[r for r in test if r['origin']=='exam'])]:
        s=np.stack([scoremap[r['key']] for r in subset])
        data[task]=evaluate(subset,menu,s)
        print(task,data[task])
        pred=menu[np.argsort(-s,axis=1)]
        for r,a in zip(subset,pred):
            keep.append(dict(task=task,path=r['path'],truth=r['id'],prediction=a[0],top3='|'.join(a[:3])))
    assert data['gross_val']==selected['selected']['validation']
    # Upper bound for the optional study filter. Never substituted for unassisted accuracy.
    counts=Counter(SITE[k] for k in menu)
    hinted=np.stack([np.where(np.array([SITE[k]==SITE[r['id']] for k in menu]),scoremap[r['key']],-np.inf)
                     if counts[SITE[r['id']]]>=2 else scoremap[r['key']] for r in test])
    data['gross_with_true_site']=evaluate(test,menu,hinted)
    print('true site supplied',data['gross_with_true_site'])
    with (OUT/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(keep[0]))
        writer.writeheader();writer.writerows(keep)
    save(stats,OUT/'report.json')
    print('single group',stats['models']['gross']['single_group'])
    print('new',stats['gross_update']['new_classes'])
def deploy():
    from shutil import copy2
    stats=load(OUT/'report.json')
    if stats['evaluation']['gross_test']['correct']<=stats['previous_gross']['gross_test']['correct']:
        raise ValueError('新版本首选未提升，保留旧版')
    assert stats['evaluation']['micro_test']==load(OUT/'base/report.json')['evaluation']['micro_test']
    files=['gross.npz','report.json']
    for m in stats['models']['gross']['models']:
        meta=load(OUT/('export_'+m+'.json'))
        path=OUT/(m+'.onnx')
        digest=hashlib.sha256()
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1048576),b''):digest.update(chunk)
        assert digest.hexdigest()==meta['sha256']
        files.append(path.name)
        if m=='biomed':
            orig='microsoft/BiomedCLIP-PubMedBERT_256-vit_base_patch16_224'
            copy2(ROOT/'models'/orig.split('/')[1]/'LICENSE.md',BUNDLE/'biomed_LICENSE.md')
        else:orig='facebook/dinov2-'+m
        meta.update(model='https://huggingface.co/'+orig,license='MIT' if m=='biomed' else 'Apache-2.0',
                    change='Converted frozen visual encoder to ONNX, 224 input, CLS and patch features')
        save(meta,BUNDLE/(m+'_source.json'))
    for f in files:copy2(OUT/f,BUNDLE/f)
    for k in ['gross_pmc','gross_public']:
        copy2(ROOT/'data'/k/'NOTICE.md',BUNDLE/(k+'_NOTICE.md'))
        save([r for r in getrows() if r['origin']==k],BUNDLE/('sources_'+k+'.json'))
if __name__=='__main__':
    if '--evaluate' in sys.argv:finish()
    if '--deploy' in sys.argv:deploy()
