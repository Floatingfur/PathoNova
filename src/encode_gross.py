"""Reproducible local evaluation of additional frozen encoders. No network calls."""
from pathlib import Path
import sys,hashlib
import torch
from torch import nn
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from study_vision import ROOT, BUNDLE, load, raster
from encode_study import CACHE,save,key,encode
from gross_v21 import gross_views,prepare,reduce_views
OUT=ROOT/'runs/gross_v21'
BIO=ROOT/'models/BiomedCLIP-PubMedBERT_256-vit_base_patch16_224'
def rows():
    old=[r for r in load(OUT/'base/study_split.json') if r['kind']=='gross']
    exam={r['id'] for r in load(BUNDLE/'atlas.json') if r['kind']=='gross'}
    new=[]
    for origin,file in [('gross_public','public'),('gross_pmc','pmc')]:
        p=ROOT/'data'/origin/(file+'.json')
        if p.is_file():
            for r in load(p):
                if not r.get('train') or r['id'] not in exam or '需核对' in r.get('note',''):continue
                assert r['kind']=='gross' and r['license'] and r['author'] and r['url'] and r['license_url']
                new.append(dict(r,origin=origin,group='external-'+str(r['group']),key=key(r),split='train'))
    return old,new
def readbio():
    path=BIO/'open_clip_pytorch_model.bin'
    with path.open('rb') as f:
        m=hashlib.sha256()
        for a in iter(lambda:f.read(1048576),b''):m.update(a)
    assert m.hexdigest()=='52cc993c5c5ff962bd0c60931874bc001e7e9b41666a385530f4a036294576be'
    return torch.load(path,map_location='cpu',weights_only=True)
class Net(nn.Module):
    def __init__(self,name):
        super().__init__()
        self.name=name
        if name in ('base','large'):
            from transformers import Dinov2Model
            self.img=Dinov2Model.from_pretrained(str(ROOT/('models/dinov2-'+name)),local_files_only=True)
            emb=self.img.embeddings
            pos=emb.interpolate_pos_encoding(torch.zeros(1,257,self.img.config.hidden_size),224,224)
            emb.position_embeddings=nn.Parameter(pos.detach(),requires_grad=False)
        elif name=='biomed':
            import timm
            self.img=timm.create_model('vit_base_patch16_224',num_classes=0)
            state=readbio()
            self.img.load_state_dict({k[13:]:v for k,v in state.items() if k.startswith('visual.trunk.')})
            self.proj=nn.Linear(768,512,bias=False)
            self.proj.weight.data.copy_(state['visual.head.proj.weight'])
        else: raise KeyError(name)
    def forward(self,x):
        v=self.img(x).last_hidden_state if self.name in ('base','large') else self.img.forward_features(x)
        a=[v[:,0],v[:,1:].mean(1)]
        if self.name=='biomed':a.append(self.proj(v[:,0]))
        return torch.cat([nn.functional.normalize(u,dim=1) for u in a],1)
def read(row):
    return gross_views(raster(ROOT/row['path']))
@torch.no_grad()
def extract(name,data,export=False):
    folder=CACHE/('gross_'+name)
    folder.mkdir(exist_ok=True,parents=True)
    pending=[r for r in data if not (folder/(r['key']+'.npy')).exists()]
    print(name,len(pending),'new',flush=True)
    if not pending and not export:return
    model=Net(name).eval()
    if export:
        import onnxruntime as ort
        p=OUT/(name+'.onnx')
        torch.onnx.export(model,torch.randn(2,3,224,224),str(p),opset_version=16,
                         input_names=['x'],output_names=['z'],dynamic_axes={'x':{0:'batch'},'z':{0:'batch'}})
        so=ort.SessionOptions();so.intra_op_num_threads=4
        net=ort.InferenceSession(str(p),so,providers=['CPUExecutionProvider'])
        x=torch.randn(3,3,224,224)
        err=float(abs(net.run(None,{'x':x.numpy()})[0]-model(x).numpy()).max())
        assert err<.0003
        print('ONNX',name,err,flush=True)
        save(dict(max_error=err,sha256=hashlib.sha256(p.read_bytes()).hexdigest()),OUT/('export_'+name+'.json'))
        del net
    device='cuda' if torch.cuda.is_available() else 'cpu'
    model=model.to(device)
    with ThreadPoolExecutor(4) as ex:
        step=2 if name=='large' else 4
        for n in range(0,len(pending),step):
            cur=pending[n:n+step]
            x=prepare(np.concatenate(list(ex.map(read,cur))),name)
            z=model(torch.from_numpy(x).to(device)).cpu().numpy()
            for r,v in zip(cur,np.split(z,len(cur))):
                np.save(folder/(r['key']+'.npy'),reduce_views(v))
            if n%80==0:print(n,flush=True)
    del model
    torch.cuda.empty_cache()
if __name__=='__main__':
    torch.set_num_threads(4);torch.manual_seed(641)
    old,new=rows()
    for name in sys.argv[1:]:
        if name in ['base','biomed','large']:extract(name,old+new,'--export' in sys.argv)
        elif name in ['lunit','dinov2']:encode(name,{r['key']:r for r in old+new},False)
