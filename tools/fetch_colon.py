"""Out-of-source evaluation. Sample a fixed, balanced set of CRC-VAL-HE-7K patches."""
import random, hashlib, json, requests, zipfile, io
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
dst=ROOT/'data/colon'
(dst/'images').mkdir(parents=True,exist_ok=True)
archive=ROOT/'work/CRC-VAL-HE-7K.zip'
source='https://zenodo.org/records/1214456'
def check():
    if not archive.exists():return False
    h=hashlib.md5()
    with archive.open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()=='2fd1651b4f94ebd818ebf90ad2b6ce06'
if not check():
    with requests.get(source+'/files/'+archive.name+'?download=1',stream=True,timeout=60) as r:
        r.raise_for_status()
        with archive.open('wb') as f:
            for b in r.iter_content(2**20):f.write(b)
    if not check():raise RuntimeError('Original archive failed MD5')
rows=[]
with zipfile.ZipFile(archive) as z:
    for c,k in [('NORM','normal'),('TUM','colorectal_adenocarcinoma')]:
        paths=sorted(n for n in z.namelist() if '/'+c+'/' in n and n.endswith('.tif') and not Path(n).name.startswith('.'))
        print(c,len(paths))
        for n in random.Random(542).sample(paths,100):
            image=Image.open(io.BytesIO(z.read(n))).convert('RGB')
            file=dst/'images'/(Path(n).stem+'.png')
            image.save(file)
            rows.append(dict(id=k,source='CRC-VAL-HE-7K',origin='colon',kind='micro',organ='结肠',
                 view='field',path=file.relative_to(ROOT).as_posix(),train=False,group='CRC-VAL-HE-7K',
                 url=source,license='CC BY 4.0',license_url='https://creativecommons.org/licenses/by/4.0/',
                 author='Jakob Nikolas Kather, Niels Halama, Alexander Marx',original=n,
                 note='仅外部测试，原始标注 '+c+'，TIFF 转 PNG。'))
(dst/'colon.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
