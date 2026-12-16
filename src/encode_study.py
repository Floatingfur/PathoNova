"""Frozen backbone comparison. Cache is keyed by all actual image bytes and view type."""
import argparse, os, hashlib, json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from study_vision import ROOT,BUNDLE,raster,views,inputs,norm,pool,load
CACHE=ROOT/'work/feature_cache_v2'
def save(obj,p):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def sources():
    for name in ['photos','exam','tcga','external','normal','hpa','colon','esd','nct']:
        p=ROOT/'data'/name/(name+'.json')
        if name=='photos' and (p.parent/'cleaned.json').exists():p=p.parent/'cleaned.json'
        if p.exists():
            for a in load(p):yield dict(a,origin=name)
def key(row):
    p=ROOT/row.get('train_path',row['path'])
    paths=[p]+[ROOT/r['path'] for r in row.get('patches',[])]
    sha=hashlib.sha256()
    for path in paths:sha.update(hashlib.sha256(path.read_bytes()).digest())
    return sha.hexdigest()
def read_views(item):
    k,row=item
    im=raster(ROOT/row.get('train_path',row['path']))
    basic=views(im)
    if row.get('patches'):
        return k,np.concatenate([basic,views(im,[raster(ROOT/p['path']) for p in row['patches']])[2:]])
    return k,basic

class Encoder(nn.Module):
    def __init__(self,name):
        super().__init__()
        self.name=name
        if name=='clip':
            from model import load_clip
            self.net=load_clip(device='cpu').vision_model
        elif name=='dinov2':
            from transformers import Dinov2Model
            self.net=Dinov2Model.from_pretrained(str(ROOT/'models/dinov2'),local_files_only=True)
            # Fixed 224 input: precompute exactly the position embedding used by HF.
            emb=self.net.embeddings
            pos=emb.interpolate_pos_encoding(torch.zeros(1,257,384),224,224)
            emb.position_embeddings=nn.Parameter(pos.detach(),requires_grad=False)
        else:
            from safetensors.torch import load_file
            import timm
            self.net=timm.create_model('vit_small_patch16_224',num_classes=0)
            self.net.load_state_dict(load_file(str(ROOT/'models/lunit/model.safetensors')))
    def forward(self,x):
        if self.name=='lunit':
            out=self.net.forward_features(x)
        elif self.name=='clip':
            out=self.net(pixel_values=x).last_hidden_state
        else:
            out=self.net(x).last_hidden_state
        return F.normalize(torch.cat([F.normalize(out[:,0],dim=-1),F.normalize(out[:,1:].mean(1),dim=-1)],1),dim=1)
def export(name,m):
    import onnxruntime as ort
    out=BUNDLE/(name+'.onnx')
    m=m.cpu().float().eval()
    dummy=torch.randn(2,3,224,224)
    torch.onnx.export(m,dummy,str(out),opset_version=16,input_names=['x'],output_names=['z'],
        dynamic_axes={'x':{0:'batch'},'z':{0:'batch'}})
    so=ort.SessionOptions();so.intra_op_num_threads=4
    o=ort.InferenceSession(str(out),so,providers=['CPUExecutionProvider'])
    x=torch.randn(3,3,224,224)
    err=float(abs(o.run(None,{'x':x.numpy()})[0]-m(x).detach().numpy()).max())
    print('ONNX',name,err,flush=True)
    assert err<.0003
    save({'max_error':err,'sha256':hashlib.sha256(out.read_bytes()).hexdigest()},ROOT/'runs/study'/('export_'+name+'.json'))

@torch.no_grad()
def encode(name,rows,force_export):
    path=CACHE/name
    path.mkdir(parents=True,exist_ok=True)
    todo=[(k,r) for k,r in rows.items() if not (path/(k+'.npy')).exists() and (name!='clip' or r['origin'] in ('photos','exam'))]
    print(name,len(todo),'new',flush=True)
    if not todo and not force_export:return
    m=Encoder(name).eval()
    if force_export and name!='clip':export(name,m)
    device='cuda' if torch.cuda.is_available() else 'cpu'
    m=m.to(device)
    with ThreadPoolExecutor(4) as executor:
        for i in range(0,len(todo),6):
            batch=list(executor.map(read_views,todo[i:i+6]))
            inp=inputs(np.concatenate([b for k,b in batch]),name)
            with torch.autocast(device,enabled=device=='cuda'):
                z=m(torch.from_numpy(inp).to(device)).float().cpu().numpy()
            start=0
            for k,b in batch:
                vec=z[start:start+len(b)]
                pooled=[pool(vec[:6])]
                if len(vec)>6:pooled.append(pool(np.concatenate([vec[:2],vec[6:]])))
                np.save(path/(k+'.npy'),np.stack(pooled))
                start+=len(b)
            if i%150==0:print(name,i,flush=True)
    del m
    torch.cuda.empty_cache()
def text_anchors():
    from model import build_text_anchors, load_clip
    book=load(ROOT/'data/manifests/book.json')
    tasks={}
    for k,c in book.items():
        for kind,prefix in [('gross','大体标本'),('micro','病理组织切片')]:
            if c[kind]:
                prompts=[prefix+'：'+c['name'],c['name']+'，'+'，'.join(c[kind])]
                prompts.extend(c['name']+'，'+point for point in c[kind])
                tasks[kind+'/'+k]=prompts
    tasks['micro/normal']=['正常组织学切片','正常组织结构，正常细胞形态','正常组织，苏木精伊红染色']
    tasks['router/gross']=['肉眼观察的大体病理标本','手术切除的器官实物照片']
    tasks['router/micro']=['显微镜下的病理切片','苏木精伊红染色组织细胞']
    device='cuda' if torch.cuda.is_available() else 'cpu'
    clip=load_clip(device=device)
    anchors=build_text_anchors(clip,{'classes':[dict(prompts=v) for v in tasks.values()]},device=device)
    np.savez(CACHE/'zh.npz',**dict(zip(tasks,anchors.cpu().numpy())))
    save(tasks,ROOT/'runs/study/prompts.json')
    print('text anchors',len(tasks),flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--export',action='store_true')
    ap.add_argument('--text',action='store_true')
    ap.add_argument('--models',nargs='+',default=['lunit','dinov2','clip'])
    opt=ap.parse_args()
    BUNDLE.mkdir(exist_ok=True,parents=True)
    CACHE.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(4)
    torch.manual_seed(45)
    snapshot=list(sources())
    rows={key(r):r for r in snapshot if (r['train'] and '需核对' not in r.get('note','')) or 'HiESD' in r['source'] or r['origin']=='colon'}
    for model in opt.models:encode(model,rows,opt.export)
    if opt.text:text_anchors()
    save(snapshot,CACHE/'encoded.json')
