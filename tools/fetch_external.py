"""验证或补齐已审核的教学图像，默认只读、离线。

python tools/fetch_external.py
python tools/fetch_external.py --fetch-missing

文件来源、图名、许可证、SHA-256 和标签在 data/external/external.json 及 data/esd/esd.json。
脚本只消费固定的逐图清单，不接受关键词搜索结果，不传输本地图像。
"""
import argparse
import csv
import hashlib
import io
import json
import struct
import time
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'external'
CACHE = ROOT / 'work' / 'external'
HIESD = {
    'ESD_40X_Quality_Assessment_Mask': (54172445, 'd16d8da7a09fb8036c9f951646d9baee'),
    'ESD_40X_Thumbnail_downsample64': (54172451, '5bf01354de933791a3f62f25274c37e8'),
    'ESD_40X_annotation_downsample64': (54172424, '6fd6d1c5a51457a3d4608300d8f9f8bf'),
}
PATIENT_MAP = ('https://huggingface.co/datasets/JSGe-AI/HiESD/resolve/'
               '89878d1841ef7ca3830ba23f7844bac4cc0cdb7a/patient_slide_mapping.csv')
MAP_SHA256 = 'f3ab7a37c7915d5c241a3e1399c8b428c03061cd6086f364b0f29aa3e983db67'
PERMITTED_HOSTS = {'ndownloader.figshare.com', 'thumb.wikimedia.org', 'huggingface.co',
                   'upload.wikimedia.org', 'wwwn.cdc.gov', 'pmc-oa-opendata.s3.amazonaws.com'}
AGENT = 'SliceIdentifyCourseProject/1.0 (teaching, microscopy curation) Python/requests'


def download(url):
    import requests
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname not in PERMITTED_HOSTS:
        raise ValueError('清单中存在未审核的下载域名')
    time.sleep(5 if parsed.hostname.endswith('wikimedia.org') else 1.5)
    r = requests.get(url, headers={'User-Agent': AGENT}, timeout=(10, 90))
    if r.status_code == 429:
        raise RuntimeError('来源限制访问频率，停止下载。建议等待秒数 ' +
                           r.headers.get('Retry-After', '请依来源页指引'))
    r.raise_for_status()
    return r.content


def archive(name, fetch):
    num, md5 = HIESD[name]
    path = CACHE / (name + '.zip')
    if not path.exists():
        if not fetch:
            raise FileNotFoundError('需要原始标注文件，请使用 --fetch-missing')
        raw = download('https://ndownloader.figshare.com/files/' + str(num))
        if hashlib.md5(raw).hexdigest() != md5:
            raise ValueError('Figshare 归档校验失败')
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    if hashlib.md5(path.read_bytes()).hexdigest() != md5:
        raise ValueError('原始文件版本或内容有变，请检查 ' + str(path))
    return zipfile.ZipFile(path)


def read_patient_map(fetch):
    path = CACHE / 'patient_slide_mapping.csv'
    if not path.exists() and not fetch:
        raise FileNotFoundError('需要原始患者映射，请使用 --fetch-missing')
    raw = path.read_bytes() if path.exists() else download(PATIENT_MAP)
    if hashlib.sha256(raw).hexdigest() != MAP_SHA256:
        raise ValueError('原始患者映射校验失败')
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    records = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    return {i['slide_id']: 'hiesd_' + i['patient_id'] for i in records}


def check_tumor_mask(z, row):
    # 按 HiESD 类别表取 tub1、tub2 和 pap，忽略黑色背景。
    member = 'ESD_40X_annotation_downsample64/' + row['slide'] + '.png'
    with Image.open(io.BytesIO(z.read(member))) as mask:
        if mask.mode != 'RGB' or list(mask.size) != row['size']:
            raise ValueError('标注与整图尺寸或格式不符')
        counts = mask.getcolors(maxcolors=65536)
    tumor = sum(n for n, c in counts if c in {(139, 0, 0), (255, 0, 255), (128, 0, 128)})
    annotated = sum(n for n, c in counts if c != (0, 0, 0))
    min_ratio = .055 if row['train'] else .14
    if (tumor, annotated) != (row['tumor_px'], row['annotated_px']) or tumor < min_ratio * annotated:
        raise ValueError('胃腺癌标注面积不一致或未达到纳入阈值')


def check_qc(z, row):
    # 官方 GrandQC 图大于 Pillow 默认安全阈值。先检查已锁定的归档指纹及
    # 逐图灰度格式与尺寸上限，再用 OpenCV 解码单张，分条带统计。
    import cv2
    import numpy as np
    raw = z.read('ESD_40X_Quality_Assessment_Mask/' + row['slide'] + '.png')
    w, h, bits, color = struct.unpack('>IIBB', raw[16:26])
    if bits != 8 or color != 0 or w*h > 550_000_000:
        raise ValueError('GrandQC 掩膜格式或尺寸异常')
    mask = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if mask is None or mask.shape != (h, w):
        raise ValueError('GrandQC 掩膜解码失败')
    counts = np.zeros(8, np.int64)
    for band in np.array_split(mask, 100):
        counts += np.bincount(band.ravel(), minlength=8)
    min_quality = .95 if row['train'] else .9
    if counts.tolist() != row['grandqc_counts'] or counts[1] < min_quality * sum(counts[1:7]):
        raise ValueError('GrandQC 结果与清单不匹配或组织内伪影比例过高')


def verify(rows, fetch=False, verify_masks=False, verify_qc=False):
    hashes, subjects, archives = set(), {True: set(), False: set()}, {}
    mapping = read_patient_map(fetch) if verify_masks or verify_qc else None

    def get_archive(name):
        if name not in archives:
            archives[name] = archive(name, fetch)
        return archives[name]

    try:
        for row in rows:
            p = (ROOT / row['path']).resolve()
            expected = ROOT / 'data' / ('esd' if row['train'] and 'HiESD' in row['source'] else 'external')
            if p.parent != (expected / 'images').resolve():
                raise ValueError('图像不在所属数据集的 images 目录中')
            if not all(row.get(k) for k in ('id', 'name', 'author', 'url', 'license',
                                             'license_url', 'source', 'group')):
                raise ValueError('标签或署名不完整 ' + row['path'])
            if row['kind'] not in ('gross', 'micro') or not isinstance(row['train'], bool):
                raise ValueError('图像类型或使用范围无效')
            if 'HiESD' in row['source']:
                train, key = row['train'], row['group']
                if (key in subjects[not train] or (not train and key in subjects[False])
                        or row['id'] != 'gastric_adenocarcinoma'):
                    raise ValueError('HiESD 跨分区患者重复、留出患者重复或病种错误')
                if mapping is not None and key != mapping[row['slide']]:
                    raise ValueError('HiESD 与作者公布的患者映射不符')
                subjects[train].add(key)
                if verify_qc:
                    check_qc(get_archive('ESD_40X_Quality_Assessment_Mask'), row)
                if verify_masks:
                    check_tumor_mask(get_archive('ESD_40X_annotation_downsample64'), row)
            missing = not p.exists()
            if missing and fetch:
                if 'member' in row:
                    raw = get_archive('ESD_40X_Thumbnail_downsample64').read(row['member'])
                else:
                    raw = download(row['download_url'])
            else:
                raw = p.read_bytes()
            h = hashlib.sha256(raw).hexdigest()
            if h != row['sha256'] or h in hashes:
                raise ValueError('图像重复或 SHA-256 不匹配，禁止替换 ' + row['path'])
            hashes.add(h)
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                if list(im.size) != row['size'] or min(im.size) < 300:
                    raise ValueError('图像尺寸异常 ' + row['path'])
            if missing:
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open('xb') as fp:
                    fp.write(raw)
    finally:
        for z in archives.values():
            z.close()
    print('校验通过', len(hashes), '张', dict(Counter(r['kind'] for r in rows)),
          '病变', len({r['id'] for r in rows}), 'HiESD 训练/留出患者数', len(subjects[True]), len(subjects[False]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch-missing', action='store_true', help='仅下载清单中缺失的图')
    parser.add_argument('--verify-masks', action='store_true', help='从 Figshare 原始标注复核 HiESD 入选条件')
    parser.add_argument('--verify-qc', action='store_true', help='需 opencv-python 及 numpy，复核 HiESD 伪影比例')
    args = parser.parse_args()
    rows = json.loads((OUT / 'external.json').read_text(encoding='utf-8'))
    rows.extend(json.loads((ROOT / 'data/esd/esd.json').read_text(encoding='utf-8')))
    verify(rows, args.fetch_missing, args.verify_masks, args.verify_qc)
