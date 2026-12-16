"""Rebuild local duplicate-photo search only after writing models/study/atlas.json."""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from gross_lookup import image_gray, describe, signature, VERSION


def build(path):
    rows = json.loads((path / 'atlas.json').read_text(encoding='utf-8-sig'))
    points, data, offsets, ids, shapes = [], [], [0], [], []
    for row in rows:
        if row['kind'] != 'gross':
            continue
        with Image.open(path / 'atlas' / ('%d.jpg' % row['i'])) as im:
            gray = image_gray(im)
        xy, d = describe(gray)
        points.append(xy)
        data.append(d)
        shapes.append(gray.shape)
        offsets.append(offsets[-1] + len(d))
        ids.append(row['i'])
    filename = path / 'gross_lookup.npz'
    np.savez_compressed(filename, version=VERSION, atlas_hash=signature(path),
                        offsets=np.array(offsets, np.int32), ids=np.array(ids, np.int32),
                        xy=np.concatenate(points), descriptors=np.concatenate(data),
                        shapes=np.array(shapes, np.int32))
    print(filename, 'photos', len(ids), 'features', offsets[-1], 'bytes', filename.stat().st_size)


if __name__ == '__main__':
    build(ROOT / 'models' / 'study')
