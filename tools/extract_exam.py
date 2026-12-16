"""Extract study photos from two local exam PDFs without rasterizing the captions.

Run with Python, Pillow and PyMuPDF. Page and resource order are specific to the
two supplied PDFs, so changing either must fail closed. Labels are educational
weak labels, not individual pathology reports. No interpolation/inpainting of
the specimen is performed. Percentage boxes are hand-reviewed on contact sheets.
"""
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
import hashlib
import json
import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "exam"
PDF_ROOT = ROOT / "data" / "raw" / "大体"
# Only reuse reviewed labels and boxes with the exact source PDFs.
_rules = ROOT / 'data' / 'private_rules' / 'exam.json'
if not _rules.is_file():
    raise FileNotFoundError('请先准备本地 PDF 的图文对应和裁剪清单 data/private_rules/exam.json')
_config = json.loads(_rules.read_text(encoding='utf-8-sig'))
EXPECTED, MAPPING, BOXES, SPECIAL, REJECT, NOTES = (
    _config[key] for key in ('EXPECTED', 'MAPPING', 'BOXES', 'SPECIAL', 'REJECT', 'NOTES')
)



def lines(table):
    return [row.split() for row in table.splitlines() if row.strip() and not row.startswith("#")]


def gather():
    pages = defaultdict(list)
    names = {}
    for refs, identifier, name in lines(MAPPING):
        names[identifier] = name
        for ref in refs.split(","):
            k, pg = ref.rstrip("m").split(":")
            pages[f"{k}{int(pg):02d}"].append(identifier)
    boxes = {key: data for key, *data in lines(BOXES)}
    paths = sorted(PDF_ROOT.rglob("*.pdf"))
    if [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths] != EXPECTED:
        raise ValueError("PDF 数目、次序或内容已变，请重新审核定位、框选及标签")
    rows, excluded, seen = [], [], {}
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    for k, path in enumerate(paths, 1):
        with fitz.open(path) as pdf:
            for page, raw in enumerate(pdf, 1):
                key = f"{k}{page:02d}"
                kind = "micro" if page >= (64 if k == 1 else 99) else "gross"
                originals = [r for r in raw.get_images() if r[2:4] != (106, 32)]
                if not originals:
                    continue
                if key not in boxes and key not in REJECT:
                    raise ValueError(("未审核的资源", key))
                cuts = boxes.get(key, ["-"] * len(originals))
                if len(cuts) != len(originals):
                    raise ValueError((key, len(cuts), len(originals)))
                if key in SPECIAL:
                    labels = iter(SPECIAL[key].split())
                else:
                    labels = None
                for j, (resource, crops) in enumerate(zip(originals, cuts), 1):
                    xref = resource[0]
                    stem = f"exam{k}_{page:03d}_{j:02d}"
                    imgkey = f"{key}_{j}"
                    for fragment, crop in enumerate(crops.split("/"), 1):
                        label = next(labels) if labels else None
                        if crop == "-":
                            excluded.append(dict(image=stem, reason=REJECT.get(key, "叠加描线")))
                            continue
                        if label is None:
                            label, = pages[key]
                        img = Image.open(BytesIO(pdf.extract_image(xref)["image"])).convert("RGB")
                        group, _, bounds = crop.lstrip("!").partition(":")
                        perc = [int(v) for v in bounds.split(",")] if bounds else [0, 0, 100, 100]
                        left, top, right, bottom = coords = [round(n * s / 100) for n, s in zip(perc, img.size * 2)]
                        assert 0 <= left < right <= img.width and 0 <= top < bottom <= img.height
                        img = img.crop(coords)
                        digest = hashlib.sha256(img.tobytes()).hexdigest()
                        if digest in seen:
                            raise ValueError(("重复的图像", stem, seen[digest]))
                        seen[digest] = stem
                        shot = OUT / "images" / (stem + (f"_{fragment}" if "/" in crops else "") + ".jpg")
                        img.save(shot, quality=96, subsampling=0)
                        note = NOTES.get(imgkey, NOTES.get(key, ""))
                        train = not crop.startswith("!") and min(img.size) >= 200 and "需核对" not in note
                        if min(img.size) < 200:
                            note = (note + " · " if note else "") + "短边不足200像素"
                        if not train and not note:
                            note = "视野受限或清晰度不足，仅供对照"
                        if k == 2 and 83 <= page <= 98:
                            note = "讲义提示传染病单元需核对" + (" · " + note if note else "")
                        # All micro fields of one teaching slide stay together.
                        specimen = f"exam_{kind}_{label}_{group if kind == 'gross' else 'slide'}"
                        if key in ("264", "265"):
                            specimen = "exam_gross_cervix_disputed"
                        if (key == "119" and j > 1) or (key == "211" and j == 1):
                            specimen = "exam_gross_valvular_vegetation"
                        rows.append(dict(id=label, name=names[label], kind=kind, path=shot.relative_to(ROOT).as_posix(),
                                         source=f"考试{k}", page=page, train=train, note=note,
                                         group=specimen, crop=coords, xref=xref, size=img.size))
    missing = set(names) - {r["id"] for r in rows}
    if missing:
        raise ValueError(("未覆盖的标签", missing))
    return rows, excluded


if __name__ == "__main__":
    rows, excluded = gather()
    for filename, values in (("exam", rows), ("excluded", excluded)):
        (OUT / f"{filename}.json").write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
    print(len(rows), "张", len(set(r["id"] for r in rows)), "类", len(excluded), "件排除")
    for kind in ("gross", "micro"):
        subset = [r for r in rows if r["kind"] == kind]
        print(kind, len(set(r["id"] for r in subset)), "类", Counter(r["train"] for r in subset))
