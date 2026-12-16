"""Fetch/rebuild the reviewed Human Protein Atlas histology views.

The checked manifests data/{normal/normal,hpa/hpa}.json are the selection.
Rerun with system Python and Pillow 10.4.0 + requests, e.g.
    python tools/fetch_normal.py                   # fetch missing and verify
    python tools/fetch_normal.py --offline --replay  # verify from cached source tiles
The source is HPA's public HE Dictionary, not TCGA or multiplex images.
See data/normal/SOURCE.md for review rationale, credits and licensing.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import math
from pathlib import Path
import re
import threading
import time

from PIL import Image
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'work' / 'normal' / 'tiles'
THREAD = threading.local()


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def verify_image(data, row):
    require(hashlib.sha256(data).hexdigest() == row['sha256'],
            'Unexpected pixels or JPEG encoder difference: ' + row['path'])
    with Image.open(io.BytesIO(data)) as im:
        im.verify()


def tile(row, x, y, offline):
    k, z = str(row['image_id']), row['level']
    path = CACHE / k / str(z) / f'{x}_{y}.jpg'
    url = f"{row['image_url'][:-4]}_files/{z}/{x}_{y}.jpg"
    require(url in row['tiles'], 'Tile not listed in reviewed URL set')
    if not path.is_file():
        if offline:
            raise FileNotFoundError(path)
        if not hasattr(THREAD, 'session'):
            s = requests.Session()
            s.headers['User-Agent'] = 'SliceIdentify-Study/2 (histology dictionary educational use)'
            s.mount('https://', HTTPAdapter(max_retries=Retry(
                total=2, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))))
            THREAD.session = s
        time.sleep(.3)
        resp = THREAD.session.get(url, timeout=25, allow_redirects=False)
        resp.raise_for_status()
        require(resp.status_code == 200 and resp.headers['Content-Type'].startswith('image/jpeg'), url)
        with Image.open(io.BytesIO(resp.content)) as im:
            im.verify()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(resp.content)
    with Image.open(path) as patch:
        return patch.convert('RGB')


def render(row, offline):
    # DZI tile edge length 254, one pixel of overlap on shared edges.
    ds = row['native_downsample']
    w, h = row['width'], row['height']
    level = row['level']
    require(1 <= level <= math.ceil(math.log2(max(w, h))), 'Invalid level')
    require(ds == 2 ** (math.ceil(math.log2(max(w, h))) - level), 'Invalid zoom')
    x0, y0, x1, y1 = row['bbox']
    require(0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h, 'Invalid crop')
    require(not x0 % (254*ds) and not y0 % (254*ds), 'Invalid tile origin')
    if row['view'] == 'overview':
        require((x0, y0, x1, y1) == (0, 0, w, h), 'Incomplete overview')
    elif row['id'] != 'normal':
        require(row['annotation'] in ('Tumor cells', 'Tumor cell'), 'Missing tumour annotation')
        px, py = row['annotation_xy']
        require(x0 <= px < x1 and y0 <= py < y1, 'Annotated tumour missing')
    view = Image.new('RGB', (math.ceil((x1-x0)/ds), math.ceil((y1-y0)/ds)), 'white')
    for dy in range(0, view.height, 254):
        for dx in range(0, view.width, 254):
            x, y = (x0//ds+dx)//254, (y0//ds+dy)//254
            src = tile(row, x, y, offline)
            a, b = int(x > 0), int(y > 0)
            right, bottom = a+min(254, view.width-dx), b+min(254, view.height-dy)
            require(src.width >= right and src.height >= bottom, 'Incorrect source dimensions')
            view.paste(src.crop((a, b, right, bottom)), (dx, dy))
    buf = io.BytesIO()
    view.save(buf, format='JPEG', quality=96, subsampling=0)
    return buf.getvalue()


def process(row, args):
    k = str(row['image_id'])
    require(k.isdigit() and 'hpa_'+k == row['group'], 'Invalid HPA identifier')
    require(re.fullmatch(r'https://images\.proteinatlas\.org/dictionary_images/[A-Za-z0-9_]+\.dzi',
                         row['image_url']), 'Unsupported source')
    collection = 'normal' if row['id'] == 'normal' else 'hpa'
    expected = (ROOT / 'data' / collection / 'images').resolve()
    path = (ROOT / row['path']).resolve()
    require(path.parent == expected and path.name.startswith('hpa_'+k+'_')
            and path.suffix == '.jpg', 'Unexpected file path')
    if path.exists():
        verify_image(path.read_bytes(), row)
        if not args.replay:
            return
    data = render(row, args.offline)
    verify_image(data, row)
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='Never use the network')
    parser.add_argument('--replay', action='store_true', help='Rebuild each view in memory as a check')
    args = parser.parse_args()
    rows = []
    for subset in ['normal', 'hpa']:
        manifest = ROOT / 'data' / subset / (subset+'.json')
        rows.extend(json.loads(manifest.read_text('utf8')))
    require(len({r['sha256'] for r in rows}) == len(rows), 'Duplicate image')
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda r: process(r, args), rows))
    print('Verified', len(rows), 'images from', len({r['group'] for r in rows}), 'HPA sections')


if __name__ == '__main__':
    main()
