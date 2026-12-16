"""离线核验公开大体教学照片，指定 --fetch-missing 时仅补齐清单内缺失的文件。

python tools/fetch_public_gross.py
python tools/fetch_public_gross.py --fetch-missing

来源及署名见 data/gross_public/NOTICE.md 与 public.json。
"""
import argparse
import hashlib
import io
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'gross_public'
HOSTS = {'thumb.wikimedia.org', 'upload.wikimedia.org', 'wwwn.cdc.gov'}
USER_AGENT = 'SliceIdentifyCourseProject/1.0 (teaching, gross pathology curation) Python/requests'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def download(url):
    import requests

    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.netloc not in HOSTS:
        raise ValueError('下载地址不在来源清单内')
    time.sleep(12 if parsed.netloc.endswith('wikimedia.org') else 3)
    response = requests.get(url, headers={'User-Agent': USER_AGENT},
                            allow_redirects=False, timeout=(15, 60))
    if response.status_code == 429:
        delay = response.headers.get('Retry-After', '请参照来源页')
        raise RuntimeError(f'来源正在限流，已停止下载。建议等待秒数 {delay}')
    if response.status_code != 200:
        raise RuntimeError(f'来源响应 {response.status_code}，请核对文件详情页')
    return response.content


def prepare(raw, row):
    if digest(raw) != row['source_sha256']:
        raise ValueError('来源文件版本已变化，请人工核实 ' + row['url'])
    if 'crop' not in row:
        return raw
    if urlsplit(row['download_url']).hostname == 'wwwn.cdc.gov':
        raise ValueError('本清单仅保留原版 CDC 文件')
    with Image.open(io.BytesIO(raw)) as image:
        x0, y0, x1, y1 = row['crop']
        if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height):
            raise ValueError('裁切坐标越界')
        buf = io.BytesIO()
        image.crop(row['crop']).save(buf, 'JPEG', quality=96, subsampling=0)
        return buf.getvalue()


def verify(fetch=False):
    rows = read(OUT / 'public.json')
    ids = {r['id']: r['name'] for r in read(ROOT / 'data/exam/exam.json')
           if r['kind'] == 'gross'}
    if not rows:
        raise ValueError('大体照片清单为空')
    seen_paths, seen_urls, seen_hashes = set(), set(), set()
    for p in [ROOT / 'data/external/external.json', ROOT / 'data/external/excluded.json',
              OUT / 'excluded.json']:
        for old in read(p):
            if old.get('url'):
                seen_urls.add(old['url'])
            if old.get('sha256'):
                seen_hashes.add(old['sha256'])
    for row in rows:
        if (row['kind'] != 'gross' or row['train'] is not True
                or ids.get(row['id']) != row['name']):
            raise ValueError('类别或用途不匹配 ' + row['path'])
        if not all(row.get(key) for key in ['group', 'title', 'source', 'author', 'license',
                                             'license_url', 'url', 'download_url', 'note']):
            raise ValueError('来源信息不完整 ' + row['path'])
        if not re.fullmatch(r'data/gross_public/images/(wm|phil)_[0-9]+\.jpg', row['path']):
            raise ValueError('文件名不符合清单规则')
        path = ROOT / row['path']
        if path.resolve().parent != (OUT / 'images').resolve():
            raise ValueError('路径超出已审核目录')
        hashes = {row['source_sha256'], row['sha256']}
        if path in seen_paths or row['url'] in seen_urls or hashes & seen_hashes:
            raise ValueError('重复条目 ' + row['path'])
        seen_paths.add(path)
        seen_urls.add(row['url'])
        seen_hashes.update(hashes)
        missing = not path.is_file()
        if missing and not fetch:
            raise FileNotFoundError(f'{path} 不存在，请使用 --fetch-missing 补齐')
        raw = prepare(download(row['download_url']), row) if missing else path.read_bytes()
        if digest(raw) != row['sha256']:
            raise ValueError('文件与清单不符，请检查版本和 JPEG 编码环境 ' + row['path'])
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            if im.format != 'JPEG' or list(im.size) != row['size'] or min(im.size) < 300:
                raise ValueError('图片规格不符 ' + row['path'])
        if missing:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(raw)
    print(f"核验通过，共 {len(rows)} 张大体照片，{len({r['id'] for r in rows})} 类，"
          f"{len({r['group'] for r in rows})} 组。")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch-missing', action='store_true', help='按清单补齐缺失图片')
    verify(parser.parse_args().fetch_missing)
