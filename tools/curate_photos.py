"""Reproducible review of the original numbered contact sheets. Never modify raw data."""
from pathlib import Path
from collections import Counter
from PIL import Image,ImageOps
import csv, json, hashlib, py7zr, numpy as np, cv2
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'data/raw'
MAN=ROOT/'data/manifests'
D=ROOT/'data/photos'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

# Review ordinals refer to one local manifest and archive only.
_rules = ROOT / 'data' / 'private_rules' / 'photos.json'
if not _rules.is_file():
    raise FileNotFoundError('请先准备本地复核清单 data/private_rules/photos.json')
_config = json.loads(_rules.read_text(encoding='utf-8-sig'))
MISLABEL = {int(k): v for k, v in _config['MISLABEL'].items()}
REJECT = {key: set(indices) for key, indices in _config['REJECT'].items()}
MARKED = set(_config['MARKED'])
ARCHIVE = _config['ARCHIVE']
CROP = {int(k): tuple(v) for k, v in _config['CROP'].items()}

def prepare():
    (D/'images').mkdir(exist_ok=True,parents=True)
    old=MAN/'dataset.csv'
    archive=next(RAW.glob('*.7z'))
    if sha(old)!='add9aef973278adf8e372f0fe7b063108f55d46905d17c695b25a361423c7145' or sha(archive)!='59e9640f670acd55a33cd9b110de2a4bcec79596f947b0bb7a82c6921645f8ff':
        raise RuntimeError('原始清单或压缩包更改，需先核对审核序号。')
    rows=list(csv.DictReader(old.open(encoding='utf-8-sig')))
    items=[(RAW/r['rel'],r['class_id'],r['student']) for r in rows]
    folder=ROOT/'work/archive'
    with py7zr.SevenZipFile(archive) as z:
        assert all('..' not in Path(i).parts and not Path(i).is_absolute() and Path(i).suffix in ('','.jpg') for i in z.getnames())
        z.extractall(folder)
    ar=sorted(folder.rglob('*.jpg'))
    assert len(ar)==len(ARCHIVE) and len(rows)==656
    items.extend((p,k,'archive') for p,k in zip(ar,ARCHIVE))
    paths={p for p,_,_ in items}
    extras=sorted(p for p in RAW.rglob('*') if p.is_file() and p not in paths and p.suffix.lower() not in ('.pdf','.7z'))
    items.extend((p,'','') for p in extras)
    audit=[]; keep=[]; seen={}; low=[]
    for i,(p,k,person) in enumerate(items):
        digest=sha(p)
        entry=dict(index=i,original=p.relative_to(ROOT).as_posix(),sha256=digest,old_id=k,id=MISLABEL.get(i,k),status='exclude',reason='')
        audit.append(entry)
        try:
            with Image.open(p) as im: im=ImageOps.exif_transpose(im).convert('RGB')
        except (OSError,ValueError) as exc:
            entry['reason']='无法解码或非图片'
            continue
        if digest in seen:
            entry['reason']='完全重复 #%d'%seen[digest]
            continue
        seen[digest]=i
        reason=next((key for key,group in REJECT.items() if i in group),'')
        if reason or not k or min(im.size)<200:
            entry['reason']=reason or ('分辨率不足' if k else '原标签不明或无对应病灶')
            continue
        sm=np.array(im.convert('L').resize((48,48)),dtype=np.float32)
        if sm.std()<5:
            entry['reason']='对比度不足';continue
        vec=(sm.flatten()-sm.mean())/(sm.std()*48)
        near=next((j for j,v in low if v@vec>.967),None)
        if near is not None:
            entry['reason']='近重复 #%d'%near; continue
        low.append((i,vec))
        train=i not in MARKED or i in CROP
        entry.update(status='eligible' if train else 'study',reason=('纠正原分类。' if k!=entry['id'] else '')+('保留' if train else '图上有标记或文字，仅复习'))
        file=D/'images'/(digest[:18]+'.jpg')
        im.thumbnail((1600,1600),Image.LANCZOS)
        im.save(file,quality=96,subsampling=0)
        extra={}
        if i in CROP:
            box=tuple(round(v*im.size[j%2]) for j,v in enumerate(CROP[i]))
            crop=file.with_name(file.stem+'_roi.jpg')
            im.crop(box).save(crop,quality=96,subsampling=0)
            extra=dict(crop=box,train_path=crop.relative_to(ROOT).as_posix())
            entry['reason']+='（去标记局部）'
        keep.append(dict(**extra,id=entry['id'],kind='micro',path=file.relative_to(ROOT).as_posix(),train=train,
              group=hashlib.sha256(person.encode()).hexdigest()[:14],source='课程照片',index=i,note=('仅局部参与训练' if i in CROP else '') if train else '含标记 · 仅供对照'))
    with (MAN/'photo_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(audit[0]))
        writer.writeheader();writer.writerows(audit)
    (D/'photos.json').write_text(json.dumps(keep,ensure_ascii=False,indent=2),encoding='utf-8')
    print(Counter(r['status'] for r in audit))
    print(Counter(r['id'] for r in keep if r['train']))
    print(Counter(r['reason'] for r in audit))
if __name__=='__main__':prepare()
