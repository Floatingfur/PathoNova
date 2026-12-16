# -*- coding: utf-8 -*-
"""评测不同 TTA 策略对准确率的影响（翻转 / 多裁剪），用于决定 exe 的默认推理方式。

用法: python tools/eval_tta.py --ckpt runs/main3/best.pt --split val
"""
import os
import sys
import argparse

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from torchvision import transforms as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import common  # noqa: E402
import model as M  # noqa: E402

MEAN, STD = M.CLIP_MEAN, M.CLIP_STD


def five_crops(im, size=224, scale=256):
    """中心 + 四角 5 裁剪。"""
    im = im.resize((scale, scale), Image.BICUBIC)
    d = (scale - size) // 2
    boxes = [(d, d), (0, 0), (scale - size, 0), (0, scale - size), (scale - size, scale - size)]
    return [im.crop((x, y, x + size, y + size)) for x, y in boxes]


def to_tensor(imgs):
    tf = T.Compose([T.ToTensor(), T.Normalize(MEAN, STD)])
    return torch.stack([tf(i) for i in imgs], 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default=os.path.join(ROOT, "runs", "main3", "best.pt"))
    ap.add_argument("--split", default="val")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    device = args.device if torch.cuda.is_available() else "cpu"

    ck = torch.load(args.ckpt, map_location="cpu")
    ids = ck["classes"]
    size = int(ck.get("size", 224))
    color_norm = bool(ck.get("color_norm", True))
    clip = M.load_clip(device=device)
    clip.vision_model.load_state_dict(ck["vision"])
    clip.visual_projection.load_state_dict(ck["visual_projection"])
    clip.eval()
    anchors = ck["tex_anchors"].to(device)
    head = nn.Linear(anchors.shape[1], len(ids)).to(device)
    head.load_state_dict(ck["head"])
    head.eval()
    alpha, beta, tau = float(ck["alpha"]), float(ck["beta"]), float(ck["tau"])

    rows = [r for r in M.read_dataset_csv() if r["split"] == args.split]
    if args.limit:
        rows = rows[:args.limit]
    c2i = {c: i for i, c in enumerate(ids)}
    prep_eval = M.build_transforms(False, size, color_norm)

    res = {"none": 0, "flip": 0, "multi5": 0, "multi5+flip": 0}
    n = 0
    with torch.no_grad():
        for r in rows:
            im = Image.open(os.path.join(common.RAW, r["rel"])).convert("RGB")
            y = c2i[r["class_id"]]
            p_none = None
            acc = {}
            # 1) 无 TTA
            x = prep_eval(im)[None].to(device)
            with torch.cuda.amp.autocast(enabled=device == "cuda"):
                z = F.normalize(clip.get_image_features(pixel_values=x).float(), dim=-1)
                lg = alpha * head(z) + beta * (z @ anchors.t() / tau)
            p = F.softmax(lg.float(), 1)[0].cpu().numpy()
            acc["none"] = p
            # 2) 翻转
            xf = torch.flip(x, dims=[3])
            with torch.cuda.amp.autocast(enabled=device == "cuda"):
                z2 = F.normalize(clip.get_image_features(pixel_values=xf).float(), dim=-1)
                lg2 = alpha * head(z2) + beta * (z2 @ anchors.t() / tau)
            pf = F.softmax(lg2.float(), 1)[0].cpu().numpy()
            acc["flip"] = (p + pf) / 2
            # 3) 5 裁剪（含翻转）
            crops = five_crops(im, size)
            if color_norm:
                crops = [M.gray_world(c) for c in crops]
            xc = to_tensor(crops).to(device)
            with torch.cuda.amp.autocast(enabled=device == "cuda"):
                zc = F.normalize(clip.get_image_features(pixel_values=xc).float(), dim=-1)
                lgc = alpha * head(zc) + beta * (zc @ anchors.t() / tau)
            pc = F.softmax(lgc.float(), 1).cpu().numpy()
            with torch.cuda.amp.autocast(enabled=device == "cuda"):
                zcf = F.normalize(clip.get_image_features(pixel_values=torch.flip(xc, dims=[3])).float(), dim=-1)
                lgcf = alpha * head(zcf) + beta * (zcf @ anchors.t() / tau)
            pcf = F.softmax(lgcf.float(), 1).cpu().numpy()
            acc["multi5"] = pc.mean(0)
            acc["multi5+flip"] = (pc.mean(0) + pcf.mean(0)) / 2
            for k, v in acc.items():
                res[k] += int(v.argmax() == y)
            n += 1
            if n % 25 == 0:
                print("  %d/%d" % (n, len(rows)))
    print("样本 %d  (%s, %s)" % (n, args.split, os.path.basename(os.path.dirname(args.ckpt))))
    for k, v in res.items():
        print("  %-12s Top-1 = %.4f" % (k, v / max(n, 1)))


if __name__ == "__main__":
    main()
