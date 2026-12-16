"""Image identity search for local gross specimens, independent of diagnosis.

A retrieval hit identifies one slide-deck photograph after mild screenshot
edits. It is never a new case label, a model prediction or a training signal.
Ambiguous and uncertain atlas items participate as negatives and veto hits.
"""
from pathlib import Path
import hashlib
import json

import numpy as np

VERSION = 1
MAX_EDGE = 680
MIN_INLIERS = 11


def image_gray(image):
    import cv2
    a = np.asarray(image.convert('L'))
    scale = min(MAX_EDGE, max(420, max(a.shape))) / max(a.shape)
    if scale != 1:
        a = cv2.resize(a, None, fx=scale, fy=scale,
                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    return a


def describe(a, count=390):
    import cv2
    sift = cv2.SIFT_create(nfeatures=count, contrastThreshold=.022)
    kp, raw = sift.detectAndCompute(a, None)
    if raw is None:
        return np.empty((0, 2), np.float32), np.empty((0, 128), np.uint8)
    xy = np.asarray([p.pt for p in kp], np.float32)
    root = np.sqrt(raw / np.maximum(raw.sum(1, keepdims=True), 1))
    return xy, np.minimum(255, np.rint(root * 512)).astype(np.uint8)


def eligible(row):
    return (row['kind'] == 'gross' and
            not any(t in row.get('note', '') for t in ('需核对', '待核对', '存疑', '疑似', '有疑问')))


def signature(path):
    return hashlib.sha256((Path(path) / 'atlas.json').read_bytes()).hexdigest()


def correlation(source, query, transform, inliers):
    """Check pixel agreement in actual overlap; permit global brightness shifts."""
    import cv2
    qh, qw = query.shape
    sh, sw = source.shape
    scale = 220 / max(qh, qw)
    dims = round(qw * scale), round(qh * scale)
    query = cv2.resize(query, dims, interpolation=cv2.INTER_AREA)
    # Ignore interpolation margins and the surrounding screenshot frame.
    warped = cv2.warpAffine(source, transform * scale, dims, borderValue=0)
    cover = cv2.warpAffine(np.full((sh, sw), 255, np.uint8), transform * scale, dims)
    mask = cv2.erode(cover, np.ones((5, 5), np.uint8)) == 255
    if mask.mean() < .14:
        return 0
    # A second photograph outside the projected source may carry a different
    # answer. Plain borders remain acceptable, but defer on textured panels.
    outside = cv2.dilate(cover, np.ones((7, 7), np.uint8)) == 0
    if outside.mean() > .16:
        edges = cv2.Canny(query, 35, 90)
        if np.mean(outside & (edges > 0)) > .012:
            return 0
    # A border applied *after* cropping may fall inside the projection of
    # the original. Compare only tissue bounded by verified feature pairs.
    support = np.zeros_like(query)
    hull = cv2.convexHull(np.rint(inliers * scale).astype(np.int32))
    cv2.fillConvexPoly(support, hull, 255)
    mask &= support > 0
    if mask.sum() < 180:
        return 0
    a = cv2.GaussianBlur(query, (5, 5), 1)[mask].astype(np.float32)
    b = cv2.GaussianBlur(warped, (5, 5), 1)[mask].astype(np.float32)
    if min(a.std(), b.std()) < 5:
        return 0
    a -= a.mean()
    b -= b.mean()
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))


class GrossLookup:
    """Load once per worker. find(PIL.Image) returns atlas i or None."""

    def __init__(self, path):
        import cv2
        self.path = Path(path)
        self.matcher = None
        filename = self.path / 'gross_lookup.npz'
        if not filename.is_file():
            return
        with np.load(filename, allow_pickle=False) as archive:
            if int(archive['version']) != VERSION or str(archive['atlas_hash']) != signature(path):
                return
            self.xy = archive['xy']
            self.desc = archive['descriptors'].astype(np.float32)
            self.offsets = archive['offsets']
            self.ids = archive['ids']
            self.source_shapes = archive['shapes']
        atlas = json.loads((self.path / 'atlas.json').read_text(encoding='utf-8-sig'))
        self.rows = {r['i']: r for r in atlas}
        self.owner = np.repeat(np.arange(len(self.ids)), np.diff(self.offsets))
        self.matcher = cv2.FlannBasedMatcher(dict(algorithm=1, trees=3), dict(checks=36))
        self.matcher.add([self.desc])
        self.matcher.train()

    def _verify(self, ref, a, xy, desc):
        import cv2
        from PIL import Image
        lo, hi = self.offsets[ref:ref+2]
        if hi - lo < MIN_INLIERS:
            return None
        neighbors = cv2.BFMatcher().knnMatch(desc, self.desc[lo:hi], k=2)
        matches = [m for m, n in neighbors if m.distance < .76 * n.distance and m.distance < 270]
        if len(matches) < MIN_INLIERS:
            return None
        # One vote per physical feature, even if SIFT assigns multiple orientations.
        used, pairs = set(), []
        for m in sorted(matches, key=lambda v: v.distance):
            point = self.xy[lo + m.trainIdx]
            key = tuple((point / 3).astype(np.int32))
            if key not in used:
                pairs.append((point, xy[m.queryIdx]))
                used.add(key)
        if len(pairs) < MIN_INLIERS:
            return None
        source, target = np.array(pairs, dtype=np.float32).transpose(1, 0, 2).copy()
        transform, keep = cv2.estimateAffinePartial2D(
            source, target, method=cv2.RANSAC, ransacReprojThreshold=3.5,
            maxIters=700, confidence=.995, refineIters=8)
        if transform is None:
            return None
        keep = keep.ravel().astype(bool)
        count = int(keep.sum())
        if count < MIN_INLIERS or count < .65 * len(pairs):
            return None
        h, w = self.source_shapes[ref]
        hull = cv2.contourArea(cv2.convexHull(source[keep]))
        if hull / (w*h) < .035:
            return None
        if cv2.contourArea(cv2.convexHull(target[keep])) / a.size < .022:
            return None
        residual = source[keep] @ transform[:, :2].T + transform[:, 2] - target[keep]
        if np.median(np.linalg.norm(residual, axis=1)) > 1.75:
            return None
        i = int(self.ids[ref])
        with Image.open(self.path / 'atlas' / ('%d.jpg' % i)) as image:
            template = image_gray(image)
        score = correlation(template, a, transform, target[keep])
        if score < .77:
            return None
        return count, score, i

    def find(self, thumb):
        if self.matcher is None or min(thumb.size) < 90:
            return None
        a = image_gray(thumb)
        xy, desc = describe(a, 730)
        if len(xy) < MIN_INLIERS:
            return None
        desc = desc.astype(np.float32)
        rough = self.matcher.knnMatch(desc, k=2)
        votes = [self.owner[m.trainIdx] for m, n in rough
                 if m.distance < .86 * n.distance and m.distance < 280]
        counts = np.bincount(votes, minlength=len(self.ids))
        hits = []
        for ref in np.argsort(-counts)[:8]:
            if counts[ref] < 5:
                break
            hit = self._verify(int(ref), a, xy, desc)
            if hit:
                hits.append(hit)
        if not hits:
            return None
        if any(not eligible(self.rows[i]) for _, _, i in hits):
            return None
        if len({self.rows[i]['id'] for _, _, i in hits}) != 1:
            return None
        hits.sort(reverse=True)
        if len(hits)>1 and hits[1][0] > .75 * hits[0][0]:
            return None
        return hits[0][2]
