"""Fetch pinned public weights for local evaluation, verify before loading."""
import hashlib, requests, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
SOURCES=[
('facebook/dinov2-large','47b73eefe95e8d44ec3623f8890bd894b6ea2d6c','399fba97a95f22c36834418bc69373364a99af3a1153da1c0fb31db567c92e23','model.safetensors','config.json','README.md'),
('facebook/dinov2-base','f9e44c814b77203eaa57a6bdbbd535f21ede1415','d73036b56966966d07975d696bde331762f37297e2f095de8cea0040c3aa0841','model.safetensors','config.json','README.md'),
('microsoft/BiomedCLIP-PubMedBERT_256-vit_base_patch16_224','9f341de24bfb00180f1b847274256e9b65a3a32e','52cc993c5c5ff962bd0c60931874bc001e7e9b41666a385530f4a036294576be','open_clip_pytorch_model.bin','open_clip_config.json','vocab.txt','tokenizer_config.json','special_tokens_map.json','LICENSE.md','README.md')]
def fetch(a):
    name,rev,sha,model,*extras=a
    target=ROOT/'models'/name.split('/')[-1]
    target.mkdir(parents=True,exist_ok=True)
    for f in extras+[model]:
        path=target/f
        if path.exists() and (f!=model or digest(path)==sha):continue
        tmp=path.with_suffix(path.suffix+'.part')
        for attempt in range(6):
            try:
                n=tmp.stat().st_size if tmp.exists() else 0
                url='https://huggingface.co/'+name+'/resolve/'+rev+'/'+f
                if attempt%2:url=url.replace(rev,'main')
                with requests.get(url,stream=True,timeout=(10,60),headers={'Range':f'bytes={n}-'} if n else {}) as response:
                    response.raise_for_status()
                    with tmp.open('ab' if response.status_code==206 else 'wb') as fp:
                        for chunk in response.iter_content(1024*256):fp.write(chunk)
                if f==model and digest(tmp)!=sha:
                    tmp.unlink()
                    raise ValueError('checksum mismatch')
                tmp.replace(path)
                print(name, f,path.stat().st_size,flush=True)
                break
            except Exception as exc:
                print(name,f,str(exc)[:120],flush=True);time.sleep(1)
        else: print('FAILED',f,flush=True)
def digest(file):
    h=hashlib.sha256()
    with file.open('rb') as fp:
        for x in iter(lambda:fp.read(1024*1024),b''):h.update(x)
    return h.hexdigest()
if __name__=='__main__':
    list(ThreadPoolExecutor(2).map(fetch,SOURCES))
