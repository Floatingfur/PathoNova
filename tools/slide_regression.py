"""Confirm the complete set of slide/route top-3 traces against the saved v2 run."""
import os,sys,csv,json
os.environ['OPENBLAS_NUM_THREADS']='2'
from pathlib import Path
import numpy as np
from collections import Counter
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src'))
from study_vision import load,BUNDLE
from study_engine import ranking
out=root/'runs/gross_v21'
cache=root/'work/feature_cache_v2'
old=load(out/'base/study_split.json')
by={r['path']:r for r in old}
traces=list(csv.DictReader((out/'base/predictions.csv').open(encoding='utf-8-sig')))
stats={};errors={}
for task in ['micro_test','micro_val','router_test','router_val','wsi_bag','hiesd','colon']:
    h=dict(np.load(BUNDLE/('router.npz' if task.startswith('router') else 'micro.npz')))
    subset=[r for r in traces if r['task']==task]
    def getvec(r):
        return np.concatenate([np.load(cache/k/(by[r['path']]['key']+'.npy'))[int(task=='wsi_bag')] for k in ['lunit','dinov2']])
    z=np.stack([getvec(r) for r in subset])
    now=h['ids'][np.argsort(-ranking(h,z),axis=1)[:,:3]]
    err=[r['path'] for r,a in zip(subset,now) if r['top3']!='|'.join(a)]
    stats[task]=dict(n=len(now),changed_top3=len(err))
    if err:errors[task]=err
print(stats)
(out/'slide_regression.json').write_text(json.dumps(dict(results=stats,errors=errors),indent=2,ensure_ascii=False),encoding='utf8')
assert not errors
