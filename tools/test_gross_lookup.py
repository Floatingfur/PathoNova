"""Test duplicate-image retrieval only. Never report these as diagnostic results."""
import io
import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'models' / 'study'
sys.path.insert(0, str(ROOT / 'src'))
from gross_lookup import GrossLookup, eligible, signature


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def photo(index):
    with Image.open(BUNDLE / 'atlas' / ('%d.jpg' % index)) as im:
        return im.convert('RGB')


def variant(image, effect):
    im = image.copy()
    if effect in ('crop', 'combined'):
        w, h = im.size
        im = im.crop((int(.13*w), int(.11*h), int(.85*w), int(.88*h)))
    if effect in ('color', 'combined'):
        im = ImageEnhance.Color(im).enhance(.65)
        im = ImageEnhance.Brightness(im).enhance(1.14)
    if effect in ('border', 'combined'):
        im = ImageOps.expand(im, (55, 36, 68, 43), fill='#eceff1')
    if effect in ('jpeg', 'combined'):
        im.thumbnail((640, 640))
        data = io.BytesIO()
        im.save(data, 'JPEG', quality=52)
        data.seek(0)
        im = Image.open(data).convert('RGB')
    return im


def two_up(left, right):
    result = Image.new('RGB', (880, 460), 'white')
    for i, im in enumerate((left, right)):
        im = ImageOps.contain(im, (430, 450))
        result.paste(im, (i*440 + (440-im.width)//2, (460-im.height)//2))
    return result


def main():
    cv2.setRNGSeed(217)
    t0 = time.perf_counter()
    lookup = GrossLookup(BUNDLE)
    assert lookup.matcher is not None
    load_time = time.perf_counter() - t0
    cases = [r for r in load(BUNDLE/'atlas.json') if r['kind']=='gross']
    positives = [r for r in cases if eligible(r)]
    negatives = [r for r in cases if not eligible(r)]
    random.Random(217).shuffle(positives)
    stats = defaultdict(lambda: dict(n=0, exact=0, abstained=0, wrong=0))
    misses, errors, elapsed = defaultdict(list), [], []

    def check(scenario, im, key, expected=None):
        tic = time.perf_counter()
        got = lookup.find(im)
        elapsed.append(1000 * (time.perf_counter() - tic))
        count = stats[scenario]
        count['n'] += 1
        if got is None:
            count['abstained'] += 1
            if expected is not None:
                misses[scenario].append(key)
        elif expected == got:
            count['exact'] += 1
        else:
            count['wrong'] += 1
            errors.append(dict(test=scenario, query=key, expected=expected, actual=got))

    known_paths = {ROOT/r['path'] for r in load(ROOT/'data/external/external.json')}
    external = load(ROOT/'data/external/external.json')
    extra = ROOT/'data/gross_public/public.json'
    if extra.exists():
        external += [r for r in load(extra) if ROOT/r['path'] not in known_paths]
    for r in external:
        with Image.open(ROOT/r['path']) as image:
            im = image.convert('RGB')
        im.thumbnail((1700, 1700))
        check('outside_' + r['kind'], im, r['path'])
    for r in negatives:
        check('uncertain', photo(r['i']), r['i'])
    for r, s in zip(positives[:40], reversed(positives)):
        if r['id'] != s['id']:
            check('two_answers', two_up(photo(r['i']), photo(s['i'])), [r['i'],s['i']])
    print('negatives', dict(stats), errors, flush=True)
    for effect in ('combined', 'crop', 'jpeg', 'border', 'color'):
        for r in positives if effect in ('crop', 'combined') else positives[:60]:
            check(effect, variant(photo(r['i']), effect), r['i'], r['i'])
        print(effect, stats[effect], flush=True)
    report = dict(
        purpose='Near-duplicate atlas-photo retrieval, not model accuracy. No new patient labels.',
        atlas_sha256=signature(BUNDLE), index_photos=len(cases), opencv=cv2.__version__,
        scenarios='Crop retains ~55% area. JPEG quality 52, max edge 640. Border RGB #eceff1. '
                  'Color saturation x0.65, brightness x1.14. Combined uses all four. '
                  'Public controls come from data/external and data/gross_public, outside the '
                  'local atlas search index. They may be seen by the separate classifier. '
                  'Only the exact atlas image index counts as correct. Different scenarios reuse photos.',
        seed=217, n_queries=len(elapsed), load_seconds=round(load_time,3),
        median_query_ms=round(float(np.median(elapsed)),2),
        p95_query_ms=round(float(np.percentile(elapsed,95)),2),
        results=dict(stats), false_matches=errors, missed_indices=dict(misses),
        external_controls=[r['path'] for r in external])
    (BUNDLE / 'gross_lookup.report.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print('ms', report['median_query_ms'], 'p95', report['p95_query_ms'], 'errors', errors)
    assert not errors and stats['crop']['exact'] > .70*len(positives)


if __name__ == '__main__':
    main()
