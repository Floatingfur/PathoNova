"""Read central directory and selected contiguous members from the NCT training archive.
No full archive is needed. Every image is verified against its own ZIP CRC32.
"""
import io,json,requests,hashlib,zipfile,time
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'data/nct';(D/'images').mkdir(exist_ok=True,parents=True)
URL='https://zenodo.org/records/1214456/files/NCT-CRC-HE-100K.zip?download=1'
SIZE=11690284003
class Reader:
    def __init__(self):
        self.s=requests.Session()
        self.p=0;self.start=0;self.block=b''
    def seekable(self):return True
    def tell(self):return self.p
    def seek(self,n,whence=0):
        self.p=[0,self.p,SIZE][whence]+n
        return self.p
    def read(self,n=None):
        if n is None or n<0:n=SIZE-self.p
        if not (self.start<=self.p and self.start+len(self.block)>=self.p+n):
            self.fill(self.p,min(SIZE,self.p+max(n,262144)))
        from_=self.p-self.start;self.p+=n
        return self.block[from_:from_+n]
    def fill(self,a,b):
        for i in range(4):
            try:
                print(a,b,flush=True)
                with self.s.get(URL,headers={'Range':'bytes=%d-%d'%(a,b-1)},stream=True,timeout=70) as r:
                    r.raise_for_status()
                    if r.status_code!=206 or r.headers['Content-Range']!='bytes %d-%d/%d'%(a,b-1,SIZE):raise ValueError('Incorrect range')
                    self.block=r.content
                    assert len(self.block)==b-a
                    self.start=a
                    return
            except Exception:
                if i==3:raise
                time.sleep(2**i)
rd=Reader()
# Pin size and verify zip64 directory records via zipfile.
rd.fill(SIZE-16384,SIZE)
rows=[]
with zipfile.ZipFile(rd) as archive:
    for code,cid in [('NORM','normal'),('TUM','colorectal_adenocarcinoma')]:
        files=[i for i in archive.infolist() if '/'+code+'/' in i.filename and i.filename.lower().endswith('.tif') and not Path(i.filename).name.startswith('.')]
        print(code,len(files),flush=True)
        assert len(files)>1000
        for ratio in (.08,.28,.52,.74,.92):
            off=int(ratio*len(files));part=files[off:off+14]
            rd.fill(part[0].header_offset,files[off+14].header_offset)
            for member in part:
                raw=archive.read(member)
                im=Image.open(io.BytesIO(raw)).convert('RGB')
                f=D/'images'/(Path(member.filename).stem+'.png')
                if min(im.size)<200:continue
                im.save(f)
                rows.append(dict(id=cid,kind='micro',view='field',path=f.relative_to(ROOT).as_posix(),
                     source='NCT-CRC-HE-100K',group='NCT-CRC-HE-100K',train=True,organ='结肠',
                     url='https://zenodo.org/records/1214456',license='CC BY 4.0',license_url='https://creativecommons.org/licenses/by/4.0/',
                     author='Jakob Nikolas Kather, Niels Halama, Alexander Marx',original=member.filename,
                     crc32=member.CRC,sha256=hashlib.sha256(raw).hexdigest(),note='按原始组织区域标签 '+code+'，TIFF 转 PNG。'))
# Very pale, little visible tissue or large blank area, by frozen ZIP order.
assert len(rows)==140
for i in (40,45,109,124):
    rows[i].update(train=False,note='视野组织少或染色过淡')
(D/'nct.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
print('Verified',len(rows))
