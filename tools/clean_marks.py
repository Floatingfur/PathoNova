"""Keep study originals and remove visible captions from the training copies.

The reviewed mask file records pixel boxes and source SHA-256 checksums.
Normal replay requires only Pillow. Optional --detect runs local RapidOCR
text detection (no transcription) and writes *candidates* for a new review.
An OCR miss or low-contrast label can still escape the screen. Never use
the masked training images as illustrations or diagnostic evidence.
"""
from argparse import ArgumentParser
from pathlib import Path
from collections import Counter
import hashlib
import json

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data" / "photos"
WORK = ROOT / "work" / "exam"
REVIEW = DIR / "text_masks.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def detect(rows):
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    WORK.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1, det_box_thresh=0.28,
                      use_cls=False, use_rec=False, limit_side_len=960)
    with (WORK / "raw_ocr.jsonl").open("w", encoding="utf-8") as output:
        for row in rows:
            if not row["train"]:
                continue
            path = row.get("train_path") or row["path"]
            with Image.open(ROOT / path) as source:
                pixels = np.array(source.convert("RGB"))[:, :, ::-1].copy()
            boxes, _ = engine(pixels, use_cls=False, use_rec=False)
            print(json.dumps(dict(index=row["index"], path=path, boxes=boxes),
                             default=lambda value: value.tolist()), file=output, flush=True)


def candidate_boxes(polygons, w, h):
    """Filter out large tissue-like detections, pad remaining text boxes."""
    result = []
    for poly in polygons or []:
        xx, yy = zip(*poly)
        x0, y0, x1, y1 = map(round, (min(xx), min(yy), max(xx), max(yy)))
        bw, bh = x1 - x0, y1 - y0
        if bh > 58 or bw < bh * 1.25 or bw * bh > w * h * 0.065:
            continue
        margin = max(5, round(bh * 0.24))
        result.append([max(0, x0-margin), max(0, y0-margin), min(w, x1+margin), min(h, y1+margin)])
    return result


def clean(rows):
    checked = json.loads(REVIEW.read_text(encoding="utf-8"))
    required = {str(r["index"]) for r in rows if r["train"]}
    if required != set(checked):
        raise ValueError("训练候选清单有变，请重新核对文字区域")
    destination = DIR / "clean"
    destination.mkdir(exist_ok=True)
    stats = Counter()
    for row in rows:
        if not row["train"]:
            continue
        item = checked[str(row["index"])]
        rel = row.get("train_path") or row["path"]
        src = ROOT / rel
        if rel != item["path"] or digest(src) != item["sha256"]:
            raise ValueError(f"图像变动，需重新校对遮挡框：{row['index']}")
        if item.get("exclude"):
            row["train"] = False
            row.pop("train_path", None)
            row["note"] = item["exclude"] + " · 仅供对照"
            stats["excluded"] += 1
            continue
        boxes = item["boxes"]
        if not boxes:
            stats["no_text_detected"] += 1
            continue
        with Image.open(src) as image:
            rgb = image.convert("RGB")
        width, height = rgb.size
        output = rgb.copy()
        for box in boxes:
            x0, y0, x1, y1 = box
            if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
                raise ValueError(f"遮挡框越界：{row['index']}")
            # Uniform local mean color, never tissue synthesis or inpainting.
            sample = rgb.crop((max(0, x0-8), max(0, y0-8), min(width, x1+8), min(height, y1+8)))
            mean = tuple(round(v) for v in ImageStat.Stat(sample).mean)
            output.paste(mean, box)
        path = destination / (src.stem + "_clean.jpg")
        output.save(path, quality=96, subsampling=0)
        row["train_path"] = path.relative_to(ROOT).as_posix()
        row["note"] = ("局部 · " if row.get("crop") else "") + "训练图已遮挡标注"
        stats["masked"] += 1
    (DIR / "cleaned.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(stats, "train", sum(r["train"] for r in rows), "study", len(rows))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--detect", action="store_true", help="Generate detection candidates for manual review only")
    args = parser.parse_args()
    manifest = json.loads((DIR / "photos.json").read_text(encoding="utf-8"))
    if args.detect:
        detect(manifest)
    else:
        clean(manifest)
