# -*- coding: utf-8 -*-
"""生成应用图标（.ico + .png），纯 PIL 绘制，无外部素材依赖。"""
import os
import sys
import math

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")
os.makedirs(OUT, exist_ok=True)

TEAL = (45, 212, 191)
BLUE = (56, 189, 248)
NAVY = (15, 23, 42)
CARD = (27, 35, 51)


def rounded(draw, box, r, fill):
    draw.rounded_rectangle(box, radius=r, fill=fill)


def render(size=512):
    S = size * 4  # 超采样后缩小，抗锯齿
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # 背景圆角方块（深蓝渐变模拟：分层绘制）
    rounded(d, (0, 0, S, S), int(S * 0.22), NAVY)
    for i in range(48):
        t = i / 47.0
        col = (int(NAVY[0] + (CARD[0] - NAVY[0]) * t),
               int(NAVY[1] + (CARD[1] - NAVY[1]) * t),
               int(NAVY[2] + (CARD[2] - NAVY[2]) * t), 255)
        m = int(S * (0.06 + 0.30 * (1 - t)))
        rounded(d, (m, m, S - m, S - m), int(S * 0.16), col)

    # 载玻片（斜置矩形）
    slide_w, slide_h = int(S * 0.56), int(S * 0.26)
    slide = Image.new("RGBA", (slide_w, slide_h), (0, 0, 0, 0))
    ds = ImageDraw.Draw(slide)
    ds.rounded_rectangle((0, 0, slide_w - 1, slide_h - 1), radius=int(slide_h * 0.22),
                         fill=(226, 240, 255, 255))
    ds.rounded_rectangle((int(slide_w * 0.10), int(slide_h * 0.16),
                          int(slide_w * 0.90), int(slide_h * 0.84)),
                         radius=int(slide_h * 0.16), fill=(246, 250, 255, 255))
    # 组织块（紫红）
    for (cx, cy, rr, col) in [
        (0.34, 0.50, 0.13, (214, 108, 170, 255)),
        (0.52, 0.44, 0.10, (188, 82, 148, 255)),
        (0.63, 0.56, 0.12, (226, 132, 186, 255)),
        (0.78, 0.47, 0.07, (168, 72, 132, 255)),
    ]:
        ds.ellipse((slide_w * cx - slide_w * rr, slide_h * cy - slide_h * rr * 1.6,
                    slide_w * cx + slide_w * rr, slide_h * cy + slide_h * rr * 1.6), fill=col)
    slide = slide.rotate(-24, expand=True, resample=Image.BICUBIC)
    im.alpha_composite(slide, (int(S * 0.20), int(S * 0.46)))

    # 放大镜（圆圈 + 手柄），青绿描边
    cx, cy, R = int(S * 0.50), int(S * 0.40), int(S * 0.21)
    w = max(2, int(S * 0.035))
    for k in range(w):
        d.ellipse((cx - R - k, cy - R - k, cx + R + k, cy + R + k), outline=TEAL)
    ang = math.radians(48)
    x1, y1 = cx + R * math.cos(ang), cy + R * math.sin(ang)
    x2, y2 = cx + (R * 1.62) * math.cos(ang), cy + (R * 1.62) * math.sin(ang)
    d.line((x1, y1, x2, y2), fill=TEAL, width=int(S * 0.055))
    d.ellipse((x2 - w * 1.3, y2 - w * 1.3, x2 + w * 1.3, y2 + w * 1.3), fill=TEAL)

    # 镜内十字准星
    d.line((cx - R * 0.45, cy, cx + R * 0.45, cy), fill=(255, 255, 255, 200), width=max(2, int(S * 0.012)))
    d.line((cx, cy - R * 0.45, cx, cy + R * 0.45), fill=(255, 255, 255, 200), width=max(2, int(S * 0.012)))

    return im.resize((size, size), Image.LANCZOS)


def main():
    im = render(512)
    png = os.path.join(OUT, "app_icon.png")
    im.save(png)
    ico = os.path.join(OUT, "app_icon.ico")
    im.save(ico, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("写出", png)
    print("写出", ico)


if __name__ == "__main__":
    main()
