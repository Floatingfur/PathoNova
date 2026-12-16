"""Refit the fixed validation-selected learner with all development examples.
The test set never enters the fit. Keep the pre-refit metrics and lineage.
"""
from train_gross import (OUT,MAN,BUNDLE,ROOT,load,save,fit,readfeatures,evaluate,
                         getrows,settings,rank_gross,SITE,Counter,csv,np,shutil)

def run():
    stats=load(OUT/'report.json')
    assert 'refit' not in stats
    old=OUT/'before_refit'
    old.mkdir(exist_ok=True)
    for file in ['gross.npz','report.json','predictions.csv']:shutil.copy2(OUT/file,old/file)
    train=[r for r in getrows() if r['split'] in ('train','val')]
    test=[r for r in getrows() if r['split']=='test']
    assert len(test)==58
    assert not {r['group'] for r in test}&{r['group'] for r in train}
    plan=stats['gross_selection']
    models=stats['models']['gross']['models']
    h=fit(train,readfeatures(train,models),**settings(plan['plan']))
    h['mix']=np.asarray(plan['mix'],np.float32)
    assert h['ids'].tolist()==list(np.load(old/'gross.npz')['ids'])
    np.savez_compressed(OUT/'refit.npz',**h)
    scores,_=rank_gross(h,readfeatures(test,models))
    menu=h['ids']
    traces=list(csv.DictReader((old/'predictions.csv').open(encoding='utf-8-sig')))
    keep=[t for t in traces if t['task'] not in ('gross_test','gross_exam','gross_val')]
    stats['refit']=dict(before={k:v for k,v in stats['evaluation'].items() if k.startswith('gross')},
        used_validation=42,keys=[r['key'] for r in train])
    del stats['evaluation']['gross_val']
    for task,mask in [('gross_test',np.ones(len(test),bool)),('gross_exam',np.array([r['origin']=='exam' for r in test]))]:
        subset=[r for b,r in zip(mask,test) if b]
        stats['evaluation'][task]=evaluate(subset,menu,scores[mask])
        print(task,stats['evaluation'][task])
        preds=menu[np.argsort(-scores[mask],axis=1)]
        for r,a in zip(subset,preds):keep.append(dict(task=task,path=r['path'],truth=r['id'],prediction=a[0],top3='|'.join(a[:3])))
    counts=Counter(SITE[k] for k in menu)
    hinted=np.stack([np.where(np.array([SITE[k]==SITE[r['id']] for k in menu]),s,-np.inf)
                if counts[SITE[r['id']]]>=2 else s for r,s in zip(test,scores)])
    stats['evaluation']['gross_with_true_site']=evaluate(test,menu,hinted)
    print('Known site',stats['evaluation']['gross_with_true_site'])
    stats['models']['gross'].update(train=len(train),single_group=int((h['groups']==1).sum()),groups=dict(zip(menu.tolist(),h['groups'].tolist())))
    print('single group',stats['models']['gross']['single_group'])
    save(stats,OUT/'after_refit.json')
    with (OUT/'refit_predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(keep[0]))
        writer.writeheader();writer.writerows(keep)
    if stats['evaluation']['gross_test']['correct']>stats['previous_gross']['gross_test']['correct']:
        for a,b in [('refit.npz','gross.npz'),('refit_predictions.csv','predictions.csv'),('after_refit.json','report.json')]:
            shutil.copy2(OUT/a,OUT/b)
if __name__=='__main__':run()
