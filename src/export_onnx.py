# -*- coding: utf-8 -*-
"""把训练好的多模态模型导出为 ONNX，并生成 GUI 所需资源。

用法:
  python src/export_onnx.py --ckpt runs/main/best.pt --out models/final
产物:
  models/final/model.onnx     输入 image[1,3,224,224] -> prob[1,C], emb[1,512]
  models/final/classes.json   类别知识卡（顺序=模型输出顺序）
  models/final/meta.json      预处理/融合参数/指标
  models/final/gallery/*.jpg  每类代表图
"""
import os
import sys
import json
import time
import argparse
import collections

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import model as M  # noqa: E402


class ExportWrapper(nn.Module):
    def __init__(self, clip, head, anchors, alpha, beta, tau):
        super().__init__()
        self.clip = clip
        self.head = head
        self.register_buffer("anchors", anchors)
        self.alpha = alpha
        self.beta = beta
        self.tau = tau

    def forward(self, x):
        z = self.clip.get_image_features(pixel_values=x)
        z = F.normalize(z.float(), dim=-1)
        lh = self.head(z)
        lt = z @ self.anchors.t() / self.tau
        prob = F.softmax(self.alpha * lh + self.beta * lt, dim=-1)
        return prob, z


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default=os.path.join(common.RUNS, "main", "best.pt"))
    ap.add_argument("--out", default=os.path.join(common.MODELS, "final"))
    ap.add_argument("--opset", type=int, default=14)
    ap.add_argument("--metrics", default="", help="额外并入 meta 的指标 json")
    ap.add_argument("--no-gallery", action="store_true")
    args = ap.parse_args()

    out = args.out
    os.makedirs(out, exist_ok=True)
    ck = torch.load(args.ckpt, map_location="cpu")
    ids = ck["classes"]
    anchors = ck["tex_anchors"].float()
    alpha, beta, tau = float(ck["alpha"]), float(ck["beta"]), float(ck["tau"])
    size = int(ck.get("size", 224))
    color_norm = bool(ck.get("color_norm", True))
    print("checkpoint: %s" % args.ckpt)
    print("类别 %d, best epoch %s, best val top1 %.4f" % (
        len(ids), ck.get("best_epoch"), ck.get("best_val_top1", -1)))

    clip = M.load_clip(device="cpu")
    clip.vision_model.load_state_dict(ck["vision"])
    clip.visual_projection.load_state_dict(ck["visual_projection"])
    clip.eval()

    head = nn.Linear(anchors.shape[1], len(ids))
    head.load_state_dict(ck["head"])
    head.eval()

    net = ExportWrapper(clip, head, anchors, alpha, beta, tau).eval()

    dummy = torch.randn(1, 3, size, size)
    onnx_path = os.path.join(out, "model.onnx")
    with torch.no_grad():
        prob_t, emb_t = net(dummy)
    t0 = time.time()
    torch.onnx.export(
        net, (dummy,), onnx_path,
        input_names=["image"], output_names=["prob", "emb"],
        dynamic_axes={"image": {0: "batch"}, "prob": {0: "batch"}, "emb": {0: "batch"}},
        opset_version=args.opset, do_constant_folding=True,
    )
    print("导出完成 %.1fs, %.1f MB" % (time.time() - t0, os.path.getsize(onnx_path) / 1048576))

    # ---------- 数值一致性校验 ----------
    import onnxruntime as ort
    sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    rows = M.read_dataset_csv()
    test = [r for r in rows if r["split"] == "test"][:8]
    tf = M.build_transforms(False, size, color_norm)
    max_diff = 0.0
    agree = 0
    for r in test:
        im = Image.open(os.path.join(common.RAW, r["rel"])).convert("RGB")
        x = tf(im)[None]
        with torch.no_grad():
            p1, e1 = net(x)
        p2, e2 = sess.run(None, {"image": x.numpy()})
        max_diff = max(max_diff, float(np.abs(p1.numpy() - p2).max()),
                       float(np.abs(e1.numpy() - e2).max()))
        agree += int(p1.argmax(1).item() == int(np.argmax(p2, 1)[0]))
    print("ONNX 一致性: max_abs_diff=%.2e, 前1一致 %d/%d" % (max_diff, agree, len(test)))

    # ---------- classes.json ----------
    tax = common.load_taxonomy()
    by_id = {c["id"]: c for c in tax["classes"]}
    classes = []
    for cid in ids:
        c = by_id[cid]
        classes.append(dict(
            id=c["id"], name=c["name"], en=c["en"], system=c["system"],
            definition=c["definition"], microscopy=c["microscopy"],
            differential=c["differential"], exam=c.get("exam", ""),
            slide_no=c.get("slide_no", []),
        ))
    common.save_json(classes, os.path.join(out, "classes.json"))

    # ---------- meta ----------
    meta = dict(
        version="1.0",
        onnx_file="model.onnx",
        input_size=size,
        color_norm=color_norm,
        mean=list(M.CLIP_MEAN),
        std=list(M.CLIP_STD),
        alpha=alpha, beta=beta, tau=tau,
        backbone="Chinese-CLIP ViT-B/16 (OFA-Sys/chinese-clip-vit-base-patch16)",
        arch="图像塔 ViT-B/16 + 中文文本塔 + 图文锚点对齐 + 线性分类头（视觉/文字晚期融合）",
        num_classes=len(ids),
        best_val_top1=float(ck.get("best_val_top1", -1)),
        best_epoch=int(ck.get("best_epoch", -1)),
        train_args=ck.get("args", {}),
        exported_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        onnx_max_abs_diff=max_diff,
    )
    if args.metrics and os.path.exists(args.metrics):
        meta["eval"] = json.load(open(args.metrics, encoding="utf-8"))
    common.save_json(meta, os.path.join(out, "meta.json"))

    # ---------- gallery ----------
    if not args.no_gallery:
        gdir = os.path.join(out, "gallery")
        os.makedirs(gdir, exist_ok=True)
        for cid in ids:
            cand = [r for r in rows if r["class_id"] == cid]
            cand.sort(key=lambda r: (r["split"] != "test", r["split"] != "train",
                                     -int(r["width"] or 0)))
            if not cand:
                continue
            src = os.path.join(common.RAW, cand[0]["rel"])
            try:
                with Image.open(src) as im:
                    im = im.convert("RGB")
                    w, h = im.size
                    s = min(w, h)
                    im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
                    im = im.resize((420, 420), Image.LANCZOS)
                    im.save(os.path.join(gdir, "%s.jpg" % cid), quality=86)
            except Exception as e:  # noqa: BLE001
                print("  gallery 失败 %s: %s" % (cid, e))
        print("gallery: %d 张" % len(os.listdir(gdir)))

    print("输出目录: %s" % out)
    print("  model.onnx %.1f MB" % (os.path.getsize(onnx_path) / 1048576))
    print("  classes.json / meta.json / gallery/")


if __name__ == "__main__":
    main()
