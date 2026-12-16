# -*- coding: utf-8 -*-
"""按类别生成联系表，用于复核"文件名 -> 类别"映射是否准确。

用法: python src/class_sheets.py [仅生成这些类别id,逗号分隔]
输出: work/class_sheets/<class_id>.jpg
"""
import os
import sys
import csv
import math
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
MANI = os.path.join(ROOT, "data", "manifests")
OUT = os.path.join(ROOT, "work", "class_sheets")
os.makedirs(OUT, exist_ok=True)

THUMB = 230
COLS = 5
LABEL_H = 32


def get_font(size=13):
    for p in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def main():
    only = sys.argv[1].split(",") if len(sys.argv) > 1 else None
    rows = list(csv.DictReader(open(os.path.join(MANI, "dataset.csv"), encoding="utf-8-sig")))
    by = defaultdict(list)
    for r in rows:
        by[r["class_id"]].append(r)
    font = get_font()
    for cls, arr in sorted(by.items()):
        if only and cls not in only:
            continue
        arr = sorted(arr, key=lambda x: -float(x["confidence"]))
        n = len(arr)
        cols = min(COLS, n)
        lines = math.ceil(n / cols)
        W = cols * (THUMB + 6) + 6
        H = lines * (THUMB + LABEL_H + 6) + 30
        sheet = Image.new("RGB", (W, H), (22, 22, 26))
        d = ImageDraw.Draw(sheet)
        d.text((6, 7), "%s  (n=%d)" % (cls, n), fill=(120, 220, 160), font=get_font(17))
        for k, r in enumerate(arr):
            cx = 6 + (k % cols) * (THUMB + 6)
            cy = 30 + (k // cols) * (THUMB + LABEL_H + 6)
            try:
                with Image.open(os.path.join(RAW, r["rel"])) as im:
                    im = im.convert("RGB")
                    im.thumbnail((THUMB, THUMB))
                    sheet.paste(im, (cx + (THUMB - im.width) // 2, cy + (THUMB - im.height) // 2))
            except Exception:
                d.text((cx + 4, cy + 40), "ERR", fill=(255, 80, 80), font=font)
            d.text((cx + 2, cy + THUMB + 2), r["filename"][:22], fill=(255, 210, 110), font=font)
            d.text((cx + 2, cy + THUMB + 16), "%s %s" % (r["rule"][:16], r["student"][:6]),
                   fill=(150, 150, 160), font=font)
        sheet.save(os.path.join(OUT, "%s.jpg" % cls), quality=80)
    print("已生成类别联系表 -> %s" % OUT)


if __name__ == "__main__":
    main()
