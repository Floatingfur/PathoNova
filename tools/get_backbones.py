"""Download fixed open checkpoints (safetensors, no remote code) and preserve license."""
import requests, pathlib, hashlib, json, concurrent.futures
ROOT=pathlib.Path(__file__).resolve().parents[1]
models = {
    'lunit': ('1aurent/vit_small_patch16_224.lunit_dino', '5932f87eea1ef29723e62bf279cc4345f3a81622', 'https://raw.githubusercontent.com/lunit-io/benchmark-ssl-pathology/main/LICENSE'),
    'dinov2': ('facebook/dinov2-small','ed25f3a31f01632728cabb09d1542f84ab7b0056','https://raw.githubusercontent.com/facebookresearch/dinov2/main/LICENSE')
}
def fetch(name):
    repo, rev, license_url=models[name]
    d=ROOT/'models'/name
    d.mkdir(exist_ok=True)
    base='https://huggingface.co/'+repo
    meta=requests.get('https://huggingface.co/api/models/'+repo+'/revision/'+rev+'?blobs=true',timeout=35).json()
    sha=next(r['lfs']['sha256'] for r in meta['siblings'] if r['rfilename']=='model.safetensors')
    for f in ('LICENSE','config.json','README.md','model.safetensors'):
        url=license_url if f=='LICENSE' else base+'/resolve/'+rev+'/'+f
        for i in range(3):
            try:
                r=requests.get(url,timeout=90)
                r.raise_for_status()
                if f=='model.safetensors' and hashlib.sha256(r.content).hexdigest()!=sha:
                    raise ValueError('Unexpected hash')
                (d/f).write_bytes(r.content)
                print(name,f,len(r.content),flush=True)
                break
            except Exception as e:
                if i==2:raise
    (d/'source.json').write_text(json.dumps(dict(repo=base,revision=rev,license=license_url,sha256=sha),indent=2))
if __name__=='__main__':
    list(concurrent.futures.ThreadPoolExecutor(2).map(fetch,models))
