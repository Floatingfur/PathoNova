"""The gross branch is independent of the frozen slide branch and router."""
from PIL import Image,ImageOps
import numpy as np
from study_vision import as224,inputs,norm
def gross_views(img):
    im=img.convert('RGB')
    im.thumbnail((2400,2400),Image.LANCZOS)
    a=as224(im)
    w,h=im.size
    color=ImageOps.autocontrast(im,cutoff=1,preserve_tone=True)
    b=ImageOps.contain(color,(224,224),method=Image.BICUBIC)
    x=(224-b.width)//2;y=(224-b.height)//2
    pad=np.pad(np.asarray(b),((y,224-y-b.height),(x,224-x-b.width),(0,0)),mode='edge')
    return np.stack([a,a[:,::-1],pad,as224(color.crop((w*.1,h*.1,w*.9,h*.9)))]+[
        as224(im.crop((w*x,h*y,w*(x+.62),h*(y+.62)))) for y in (0,.38) for x in (0,.38)])

def prepare(frames,name):
    return inputs(frames,'clip' if name=='biomed' else 'dinov2')
def reduce_views(z):
    return np.stack([z[:2].mean(0),z[2:4].mean(0),z[4:].mean(0)])

def blocks(small,extra):
    out={}
    for j,k in enumerate(['lunit','dinov2']):
        x=small[:,j*1536:(j+1)*1536].reshape(len(small),2,2,-1)
        for i in range(2):
            out[k+str(i)]=norm(x[:,i].reshape(len(small),-1))
    for k,x in extra.items():
        for i in range(x.shape[1]):
            dim=1024 if k=='large' else 768
            for j in range(2):
                out[k+str(i)+str(j)]=norm(x[:,i,j*dim:(j+1)*dim])
            if k=='biomed':out[k+str(i)+'2']=norm(x[:,i,1536:])
    return out

def transform(head,x):
    z=[norm(x[k]-head['mu_'+k])*np.sqrt(w) for k,w in zip(head['keys'],head['weights'])]
    return norm(np.concatenate(z,axis=1))
def score_parts(head,x):
    z=transform(head,x)
    cos=z@head['memory'].T
    ids=head['ids']
    near=np.stack([cos[:,head['labels']==j].max(1) for j in range(len(ids))],1)
    visual=cos@head['dual']
    text=norm(visual@head['anchors'])@head['anchors'].T
    parts=[norm(visual),norm(text),norm(near)]
    if 'bioanchors' in head:
        v=norm(x['biomed02']+x['biomed12'])
        logits=v@head['bioanchors'].T
        parts.append(norm(logits-logits.mean(1,keepdims=True)))
    else:parts.append(np.zeros_like(visual))
    return np.stack(parts),near
def rank_gross(head,x):
    parts,near=score_parts(head,x)
    return np.sum(parts*head['mix'][:,None,None],axis=0),near
