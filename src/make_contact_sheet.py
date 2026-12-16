# -*- coding: utf-8 -*-
"""生成联系表(contact sheet)用于人工复核图像质量与标签。

用法: python src/make_contact_sheet.py [每张图宽度] [每组数量]
输出: work/sheets/sheet_XX.jpg
"""
import os
import sys
import json
import math

sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
WORK = os.path.join(ROOT, "work")
OUT = os.path.join(WORK, "sheets")
os.makedirs(OUT, exist_ok=True)

THUMB = int(sys.argv[1]) if len(sys.argv) > 1 else 260
PER = int(sys.argv[2]) if len(sys.argv) > 2 else 12
COLS = 4
LABEL_H = 34


def get_font(size=15):
    for p in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
              r"C:\Windows\Fonts\Deng.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def main():
    recs = json.load(open(os.path.join(WORK, "file_index.json"), encoding="utf-8"))
    font = get_font(14)
    groups = [recs[i:i + PER] for i in range(0, len(recs), PER)]
    for gi, group in enumerate(groups):
        rows = math.ceil(len(group) / COLS)
        W = COLS * (THUMB + 6) + 6
        H = rows * (THUMB + LABEL_H + 6) + 6
        sheet = Image.new("RGB", (W, H), (24, 24, 28))
        d = ImageDraw.Draw(sheet)
        for k, r in enumerate(group):
            cx = 6 + (k % COLS) * (THUMB + 6)
            cy = 6 + (k // COLS) * (THUMB + LABEL_H + 6)
            p = os.path.join(RAW, r["rel"])
            try:
                with Image.open(p) as im:
                    im = im.convert("RGB")
                    im.thumbnail((THUMB, THUMB))
                    sheet.paste(im, (cx + (THUMB - im.width) // 2,
                                     cy + (THUMB - im.height) // 2))
            except Exception as e:  # noqa: BLE001
                d.text((cx + 4, cy + 40), "ERR", fill=(255, 80, 80), font=font)
            d.text((cx + 3, cy + THUMB + 2), "#%d" % (gi * PER + k + 1),
                   fill=(255, 200, 80), font=font)
            d.text((cx + 3, cy + THUMB + 16), r["stem"][:26],
                   fill=(200, 200, 200), font=font)
        sheet.save(os.path.join(OUT, "sheet_%02d.jpg" % gi), quality=82)
    print("生成 %d 张联系表 -> %s" % (len(groups), OUT))


if __name__ == "__main__":
    main()
