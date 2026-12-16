# -*- coding: utf-8 -*-
"""在验证集上标定视觉/文字融合权重 (α, β)，并输出两路各自的准确率。

用法:
  python src/tune_fusion.py --ckpt runs/main/best.pt [--write]
--write 会把最优 alpha/beta 写回 checkpoint（备份为 .orig.pt）
"""
import os
import sys
import argparse
import shutil

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import model as M  # noqa: E402


@torch.no_grad()
def collect(ckpt_path, rows, ids, device, tta=True):
    ck = torch.load(ckpt_path, map_location="cpu")
    clip = M.load_clip(device=device)
    clip.vision_model.load_state_dict(ck["vision"])
    clip.visual_projection.load_state_dict(ck["visual_projection"])
    clip.eval()
    anchors = ck["tex_anchors"].to(device)
    head = nn.Linear(anchors.shape[1], len(ids)).to(device)
    head.load_state_dict(ck["head"])
    head.eval()
    c2i = {c: i for i, c in enumerate(ids)}
    ds = M.SliceDataset(rows, c2i, False, int(ck.get("size", 224)), ck.get("color_norm", True))
    dl = DataLoader(ds, batch_size=32, shuffle=False, num_workers=4)
    tau = float(ck.get("tau", 0.07))
    LH, LS, Y = [], [], []
    for x, y in dl:
        x = x.to(device)
        with torch.cuda.amp.autocast(enabled=device == "cuda"):
            z = F.normalize(clip.get_image_features(pixel_values=x).float(), dim=-1)
            lh = head(z)
            ls = z @ anchors.t() / tau
            if tta:
                xf = torch.flip(x, dims=[3])
                z2 = F.normalize(clip.get_image_features(pixel_values=xf).float(), dim=-1)
                lh2 = head(z2)
                ls2 = z2 @ anchors.t() / tau
                lh = (lh + lh2) / 2
                ls = (ls + ls2) / 2
        LH.append(lh.float().cpu())
        LS.append(ls.float().cpu())
        Y.append(y)
    return torch.cat(LH).numpy(), torch.cat(LS).numpy(), torch.cat(Y).numpy(), ck


def acc_from(lh, ls, alpha, beta):
    logits = alpha * lh + beta * ls
    return float((logits.argmax(1) == Y_GLOBAL).mean())


Y_GLOBAL = None


def main():
    global Y_GLOBAL
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default=os.path.join(common.RUNS, "main", "best.pt"))
    ap.add_argument("--split", default="val")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    device = args.device if torch.cuda.is_available() else "cpu"

    rows_all = M.read_dataset_csv()
    ck0 = torch.load(args.ckpt, map_location="cpu")
    ids = ck0["classes"]
    rows = [r for r in rows_all if r["split"] == args.split]
    lh, ls, y, ck = collect(args.ckpt, rows, ids, device)
    Y_GLOBAL = y

    a_head = (lh.argmax(1) == y).mean()
    a_text = (ls.argmax(1) == y).mean()
    print("样本 %d | 仅视觉分类头 top1=%.4f | 仅文字锚点 top1=%.4f" % (len(y), a_head, a_text))
    best = (-1, 0.0, 1.0)
    for alpha in np.linspace(0, 1, 41):
        a = acc_from(lh, ls, alpha, 1 - alpha)
        if a > best[0]:
            best = (a, float(alpha), float(1 - alpha))
    print("融合扫描（beta=1-alpha）:")
    for alpha in [0.0, 0.2, 0.4, 0.5, 0.55, 0.6, 0.7, 0.8, 1.0]:
        print("  alpha=%.2f -> top1=%.4f" % (alpha, acc_from(lh, ls, alpha, 1 - alpha)))
    print("最优: alpha=%.3f beta=%.3f top1=%.4f" % best)
    if args.write:
        bak = args.ckpt + ".orig.pt"
        if not os.path.exists(bak):
            shutil.copy2(args.ckpt, bak)
        ck["alpha"], ck["beta"] = best[1], best[2]
        torch.save(ck, args.ckpt)
        print("已写回 %s（原文件备份 %s）" % (args.ckpt, bak))


if __name__ == "__main__":
    main()
