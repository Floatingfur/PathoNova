"""CPU multimodal retrieval. Scores are rankings, not calibrated clinical probabilities."""
import os
import time
from pathlib import Path
import numpy as np
from PIL import Image
from gross_v21 import gross_views,blocks,prepare,reduce_views,rank_gross
from gross_labels import SITE
from gross_lookup import GrossLookup,eligible
from study_vision import BUNDLE,inputs,load,norm,pool,views,open_input

def combine(x,mean,gain=None):
    # Each encoder contributes two vectors (global + local), centered on training data.
    chunks=x.reshape(len(x),-1,2,768)
    centered=norm(chunks-mean)
    if gain is not None: centered=centered*gain[None,:,:,None]
    return norm(centered.reshape(len(x),-1))
def ranking(data,x,detail=False):
    xx=combine(x,data['center'],data.get('gain'))
    cos=xx@data['memory'].T
    # Equal vote per class rather than an advantage to large classes.
    near=np.stack([cos[:,data['labels']==i].max(1) for i in range(len(data['ids']))],1)
    visual=xx@data['coef']
    text=norm(visual@data['anchors'])@data['anchors'].T
    visual_z=visual/np.maximum(np.linalg.norm(visual,axis=1,keepdims=True),1.e-6)
    weight,knn=data['mix']
    out=(1-weight)*visual_z+weight*text+knn*near
    if detail:return out,near,cos
    return out

class StudyEngine:
    def __init__(self,path=BUNDLE):
        import onnxruntime as ort
        self.path=Path(path)
        self.heads={}
        for k in ('micro','gross','router'):
            with np.load(self.path/(k+'.npz'),allow_pickle=False) as state:
                self.heads[k]=dict(state)
        self.session={}
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=min(5,os.cpu_count() or 2)
        opts.inter_op_num_threads=1
        opts.add_session_config_entry('session.intra_op.allow_spinning','0')
        for name in ('lunit','dinov2'):
            self.session[name]=ort.InferenceSession(str(self.path/(name+'.onnx')),opts,providers=['CPUExecutionProvider'])
        self.opts=opts
        self.gross_sessions={}
        self.lookup=None
        self.book=load(self.path/'book.json')
        self.refs=load(self.path/'atlas.json')
        self.pixels=np.load(self.path/'atlas_pixels.npy').astype(np.int16) if (self.path/'atlas_pixels.npy').exists() else None
    def local_match(self,thumb):
        # Independent retrieval only. Never modifies the model scores or rankings.
        if self.pixels is None:return None
        query=np.asarray(thumb.resize((32,32),Image.BILINEAR),np.int16).flatten()
        dist=np.abs(self.pixels-query).mean(1)
        j=int(dist.argmin())
        if dist[j]>3.5:return None
        r=self.refs[j]
        if r["kind"]=="gross" and not eligible(r):return None
        if any(self.refs[i]['id']!=r['id'] for i in np.flatnonzero(dist<4)):return None
        return dict(index=j,name=self.book[r['id']]['name'],kind=r['kind'],id=r['id'],note=r['note'])

    def embed(self,arr):
        return np.concatenate([pool(net.run(['z'],{'x':inputs(arr,k)})[0]) for k,net in self.session.items()])
    def gross_rank(self,im,xx):
        # Only load the larger vision encoder(s) when a gross photo is encountered.
        import onnxruntime as ort
        head=self.heads['gross']
        extra={}
        arr=gross_views(im)
        for k in head['models']:
            if k not in self.gross_sessions:
                self.gross_sessions[k]=ort.InferenceSession(str(self.path/(k+'.onnx')),self.opts,providers=['CPUExecutionProvider'])
            z=self.gross_sessions[k].run(['z'],{'x':prepare(arr,k)})[0]
            extra[k]=reduce_views(z)[None]
        return rank_gross(head,blocks(xx,extra))

    def retrieve(self,thumb,kind):
        match=self.local_match(thumb)
        if match or kind!='gross' or not (self.path/'gross_lookup.npz').is_file():return match
        if self.lookup is None:self.lookup=GrossLookup(self.path)
        j=self.lookup.find(thumb)
        if j is None:return None
        r=self.refs[j]
        return dict(index=j,name=self.book[r['id']]['name'],kind=kind,id=r['id'],note=r['note'],geometry=True)

    def predict(self,item,mode='auto',site=''):
        start=time.monotonic()
        if mode not in ('auto','micro','gross','overview'):raise ValueError('不支持的模式')
        if isinstance(item,Image.Image):
            im,patches=item.convert('RGB'),None
        else:im,patches=open_input(item)
        thumb=im.copy();thumb.thumbnail((1700,1700))
        pixels=np.asarray(thumb.resize((160,160)),dtype=np.float32)
        if min(im.size)<90 or pixels.mean(-1).std()<4 or (pixels.min(2)>244).mean()>.988:
            raise ValueError('图片过小、近空白或缺少可见组织。请换一张清晰的图。')
        if mode=='gross':patches=None
        xx=self.embed(views(im,patches))[None]
        route=self.heads['router']
        auto=str(route['ids'][ranking(route,xx)[0].argmax()])
        kind=('micro' if patches else auto) if mode=='auto' else ('micro' if mode=='overview' else mode)
        h=self.heads[kind]
        if mode=='overview' and not patches:
            # Combine overview and magnified tissue windows on a single unpyramided scan.
            arr=pixels
            tissue=(arr[:,:,0]-arr[:,:,1]>9)&(arr[:,:,2]-arr[:,:,1]>3)&(arr.mean(-1)<236)
            yy,xxs=np.nonzero(tissue)
            if yy.size>100:
                x0,y0=max(0,xxs.min()-3),max(0,yy.min()-3)
                x1,y1=min(160,xxs.max()+4),min(160,yy.max()+4)
                if (x1-x0)*(y1-y0)<.83*160**2 and min(x1-x0,y1-y0)>24:
                    w,ht=im.size
                    region=im.crop((x0*w/160,y0*ht/160,x1*w/160,y1*ht/160))
                    xx=.65*xx+.35*self.embed(views(region))[None]
        if kind=='gross' and 'models' in h:
            score,near=self.gross_rank(im,xx)
        else:
            score,near,_=ranking(h,xx,True)
        score=score[0];order=np.argsort(-score)
        if kind!='gross':site=''
        if site:
            order=np.array([i for i in order if SITE.get(h['ids'][i])==site],dtype=int)
            if not len(order):raise ValueError('当前部位没有对应的训练类别，请改用全部部位。')
        order=order[:5]
        best=order[0];cid=str(h['ids'][best])
        margin=float(score[best]-score[order[1]]) if len(order)>1 else 0.
        similarity=float(near[0,best])
        warnings=[]
        if site:
            warnings.append('已限定为'+site+'，仅在该范围内排序。')
            if len(order)==1:warnings.append('该范围仅有一个训练类别，无法鉴别。')
        if margin<.12 or similarity<.26:warnings.append('候选接近或匹配较弱，请核对原图。')
        if mode=='auto' and not patches and float(np.ptp(ranking(route,xx)))<.32:
            warnings.append('图像类型不明确，可手选切片或大体重试。')
        if int(h['groups'][best])<3:warnings.append('该类训练来源不足 3 组，仅作相似图参考。')
        if kind=='gross':warnings.append('跨标本识别较弱，建议对照课程图。')
        if cid=='normal':warnings.append('仅表示当前视野更像正常对照，不能排除其他区域有病变。')
        if patches:warnings.append('全片仅抽样部分组织，可能漏掉小病灶。')
        if not warnings:warnings=['请结合教材要点核对。']
        return dict(kind=kind,site=site,mode=mode,match=self.retrieve(thumb,kind),top=[dict(id=str(h['ids'][j]),name=self.book[str(h['ids'][j])]['name'],
                         score=round(float(score[j]),4),groups=int(h['groups'][j])) for j in order],
                    note=' '.join(warnings),weak=margin<.12 or similarity<.26,preview=thumb,
                    elapsed=round(time.monotonic()-start,2),tiles=len(patches) if patches else 0)
