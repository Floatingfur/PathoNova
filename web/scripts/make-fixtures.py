"""Generate clearly synthetic local-only images for the browser test suite."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
ROOT.mkdir(parents=True, exist_ok=True)


def draw_card(size, top, bottom, title, subtitle):
    w, h = size
    im = Image.new("RGB", size, top)
    px = im.load()
    for y in range(h):
        t = y / max(1, h - 1)
        color = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(w):
            px[x, y] = color
    d = ImageDraw.Draw(im, "RGBA")
    cx, cy = int(w * .63), int(h * .48)
    for radius, alpha in [(int(min(w, h) * .36), 52), (int(min(w, h) * .24), 74), (int(min(w, h) * .12), 105)]:
        d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=(255, 255, 255, alpha), width=2)
    for i in range(5):
        d.arc((30, int(h * .78) + i * 28, int(w * .72), int(h * .92) + i * 28), 190, 340, fill=(255, 255, 255, 65), width=1)
    d.rectangle((0, 0, w, 62), fill=(6, 12, 32, 125))
    d.text((24, 20), "SYNTHETIC TEST IMAGE  /  NOT MEDICAL", fill=(255, 255, 255, 230))
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/georgiab.ttf", max(22, int(min(w, h) * .075)))
        small = ImageFont.truetype("C:/Windows/Fonts/georgiai.ttf", max(14, int(min(w, h) * .036)))
    except OSError:
        font = ImageFont.load_default()
        small = font
    d.text((26, int(h * .2)), title, font=font, fill=(255, 255, 255, 242))
    d.text((30, h - 58), subtitle, font=small, fill=(255, 255, 255, 205))
    return im


def main():
    draw_card((640, 420), (255, 128, 78), (102, 47, 146), "COLOUR CARD 01", "PathoNova browser fixture / local only").save(ROOT / "暖橙_合成色卡.png")
    draw_card((600, 800), (36, 164, 206), (115, 130, 240), "COLOUR CARD 02", "Portrait fixture / synthetic").save(ROOT / "青蓝_合成色卡.jpg", quality=88)
    draw_card((900, 600), (139, 92, 246), (245, 116, 182), "COLOUR CARD 03", "WebP fixture / synthetic").save(ROOT / "紫粉_合成色卡.webp", quality=86)
    draw_card((640, 420), (58, 165, 132), (221, 201, 101), "COLOUR CARD 04", "BMP fixture / synthetic").save(ROOT / "金绿_合成色卡.bmp")
    draw_card((640, 420), (69, 81, 195), (187, 149, 238), "COLOUR CARD 05", "TIFF first frame / synthetic").save(ROOT / "靛紫_合成色卡.tif", compression="tiff_lzw")
    first = draw_card((400, 300), (244, 113, 127), (74, 54, 148), "FRAME 01", "First page only / 400 x 300")
    second = draw_card((520, 280), (51, 184, 154), (38, 64, 130), "FRAME 02", "Second page is ignored")
    first.save(ROOT / "多页_合成色卡.tif", save_all=True, append_images=[second], compression="tiff_lzw")

    folder = ROOT / "folder_upload"
    (folder / "心脏").mkdir(parents=True, exist_ok=True)
    (folder / "肺").mkdir(parents=True, exist_ok=True)
    draw_card((560, 380), (228, 104, 101), (103, 54, 125), "HEART / SYNTHETIC", "Folder fixture - not a medical image").save(folder / "心脏" / "测试_心肌梗死_合成图.png")
    draw_card((720, 480), (87, 168, 224), (56, 66, 148), "LUNG / SYNTHETIC", "Folder fixture - not a medical image").save(folder / "肺" / "测试_肺炎_合成图.jpg", quality=86)
    (folder / "notes.txt").write_text("This text file must be ignored by image import.\n", encoding="utf8")
    (ROOT / "损坏的图片.jpg").write_bytes(b"\xff\xd8\xff\xe0 this is not a real jpeg")
    (ROOT / "说明.txt").write_text("Not an image.\n", encoding="utf8")
    print("Fixtures written to", ROOT)


if __name__ == "__main__":
    main()
