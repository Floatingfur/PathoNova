"""Assemble the private offline course atlas. External training images stay outside dist."""
from pathlib import Path
import json,sys,shutil,hashlib
from PIL import Image,ImageOps
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'models/study'
A=D/'atlas'
def read(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8-sig'))
def main():
    A.mkdir(exist_ok=True,parents=True)
    book=read(D/'book.json')
    selected={r['path']:r['split'] for r in read('data/manifests/study_split.json')}
    photos=read('data/photos/cleaned.json' if (ROOT/'data/photos/cleaned.json').is_file() else 'data/photos/photos.json')
    rows=[];fingerprints=[]
    for r in read('data/exam/exam.json')+photos:
        k=r['id'];kind=r['kind']
        assert book[k][kind] and book[k][kind+'_pages'],(k,kind)
        with Image.open(ROOT/r['path']) as im:
            im=ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((1700,1700),Image.LANCZOS)
            im.save(A/(str(len(rows))+'.jpg'),quality=94,subsampling=0)
            fingerprints.append(np.asarray(im.resize((32,32),Image.BILINEAR),np.uint8).flatten())
            im.thumbnail((176,128),Image.LANCZOS)
            im.save(A/('s'+str(len(rows))+'.jpg'),quality=89)
        has_quiz=bool(r.get('train_path') and r['train'])
        if has_quiz:
            shutil.copy2(ROOT/r['train_path'],A/('q%d.jpg'%len(rows)))
        rows.append(dict(quiz=has_quiz,i=len(rows),id=k,kind=kind,source=r['source'],page=r.get('page',0),
                   note=r.get('note',''),split=selected.get(r['path'],'study')))
    np.save(D/'atlas_pixels.npy',np.stack(fingerprints))
    (D/'atlas.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf8')
    print('Atlas',len(rows),len({r['id'] for r in rows}))
    for f in ('normal','external','tcga','hpa','colon','esd','nct'):
        p=ROOT/'data'/f/(f+'.json')
        if p.exists():shutil.copy2(p,D/('sources_'+f+'.json'))
    for f in ('lunit','dinov2'):
        for name in ['LICENSE','source.json']:
            shutil.copy2(ROOT/'models'/f/name,D/(f+'_'+name))
    for f in ['external','normal','hpa']:
        for p in (ROOT/'data'/f).glob('*.md'):shutil.copy2(p,D/(f+'_'+p.name))
if __name__=='__main__':main()
