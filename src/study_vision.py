"""Shared raster/WSI preprocessing, for training and CPU deployment."""
import os
import sys
from pathlib import Path
import json

import numpy as np
from PIL import Image, ImageOps

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))
BUNDLE=ROOT/'models/study'
WSI=('.svs','.ndpi','.mrxs','.scn','.bif')
def read_json(p):
    return Path(p).read_text(encoding='utf-8-sig')
def load(p):
    return json.loads(read_json(p))
def norm(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1.e-7)
def raster(path):
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert('RGB')
def as224(im):
    # Keep the entire specimen and its margins. No central square cut.
    return np.asarray(im.resize((224,224),Image.BICUBIC),dtype=np.uint8)
def views(im,patches=None):
    im=im.convert('RGB')
    if max(im.size)>2400:
        im.thumbnail((2400,2400),Image.LANCZOS)
    glob=as224(im)
    if patches is None:
        # Overlapping windows retain small structures otherwise lost in the overview.
        w,h=im.size
        patches=[im.crop((int(w*x),int(h*y),int(w*(x+.60)),int(h*(y+.60))))
                 for y in (0,.4) for x in (0,.4)]
    return np.stack([glob,glob[:,::-1]]+[as224(p) for p in patches])
def pool(a):
    return np.concatenate([norm(a[:2].mean(0)),norm(a[2:].mean(0))])
def open_slide(path):
    import openslide_bin
    if sys.platform=='win32':
        dll=os.add_dll_directory(os.path.dirname(openslide_bin.__file__))
    import openslide
    return openslide.OpenSlide(str(path))
def open_input(path):
    path=Path(path)
    if path.suffix.lower() not in WSI+('.tif','.tiff'):
        return raster(path),None
    try:
        slide=open_slide(path)
    except Exception:
        if path.suffix.lower() not in WSI:
            return raster(path),None
        raise
    with slide:
        w,h=slide.dimensions
        if min(w,h)<1600:
            return slide.get_thumbnail((1200,1200)).convert('RGB'),None
        thumb=slide.get_thumbnail((1024,1024)).convert('RGB')
        arr=np.asarray(thumb,dtype=np.int16)
        mask=((arr[:,:,0]-arr[:,:,1]>10)&(arr[:,:,2]-arr[:,:,1]>4)&
              (arr.mean(-1)>65)&(arr.mean(-1)<237))
        if mask.mean()<.008:raise ValueError('全片中未找到足量 H&E 组织，建议另选视野。')
        # Near the 2x downsample used for the GDC training bags.
        sw,sh=thumb.size
        candidates=[]
        for y in range(0,h-1023,1024):
            for x in range(0,w-1023,1024):
                sy=slice(round(y*sh/h),round((y+1024)*sh/h))
                sx=slice(round(x*sw/w),round((x+1024)*sw/w))
                t=mask[sy,sx]
                if t.size and t.mean()>.40:
                    candidates.append((t.mean()+min(50,arr[sy,sx,1].std())/180,x,y))
        patches=[];coords=[]
        for score,x,y in sorted(candidates,reverse=True):
            if any(np.hypot(x-i,y-j)<min(w,h)*.12 for i,j in coords):continue
            part=slide.read_region((x,y),0,(1024,1024)).convert('RGB').resize((512,512),Image.LANCZOS)
            if np.asarray(part.convert('L')).std()<13:continue
            patches.append(part);coords.append((x,y))
            if len(patches)==5:break
        return thumb,patches if len(patches)>=3 else None
def inputs(arr,model):
    if model=='clip':
        mean=(.48145466,.4578275,.40821073);std=(.26862954,.26130258,.27577711)
    else:
        mean=(.485,.456,.406);std=(.229,.224,.225)
    arr=(arr.astype(np.float32)/255.-np.array(mean,np.float32))/np.array(std,np.float32)
    return np.ascontiguousarray(arr.transpose(0,3,1,2))
