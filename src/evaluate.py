# -*- coding: utf-8 -*-
"""模型评测：测试集指标 + 混淆矩阵 + 逐类报告 + 报告 Markdown。

用法:
  python src/evaluate.py --ckpt runs/main/best.pt --out runs/main/eval
  python src/evaluate.py --ckpt runs/final/best.pt --split test
"""
import os
import sys
import json
import argparse
from collections import Counter

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import model as M  # noqa: E402


@torch.no_grad()
def infer_ckpt(ckpt_path, rows, ids, size=224, color_norm=True, tta=True, device="cuda"):
    ck = torch.load(ckpt_path, map_location="cpu")
    clip = M.load_clip(device=device)
    clip.vision_model.load_state_dict(ck["vision"])
    clip.visual_projection.load_state_dict(ck["visual_projection"])
    clip.eval()
    import torch.nn as nn
    head = nn.Linear(ck["tex_anchors"].shape[1], len(ids)).to(device)
    head.load_state_dict(ck["head"])
    head.eval()
    net = M.SliceMultimodal(clip, len(ids), ck["tex_anchors"].to(device),
                            alpha=float(ck["alpha"]), beta=float(ck["beta"]),
                            tau=float(ck["tau"])).to(device)
    net.head = head
    net.eval()
    c2i = {c: i for i, c in enumerate(ids)}
    ds = M.SliceDataset(rows, c2i, False, size, color_norm)
    dl = DataLoader(ds, batch_size=32, shuffle=False, num_workers=4)
    probs, ys = [], []
    for x, y in dl:
        x = x.to(device)
        with torch.cuda.amp.autocast(enabled=device == "cuda"):
            _, _, _, fused = net(x)
            logits = fused.float()
            if tta:
                _, _, _, f2 = net(torch.flip(x, dims=[3]))
                logits = (logits + f2.float()) / 2
        probs.append(F.softmax(logits, 1).cpu().numpy())
        ys.append(y.numpy())
    return np.concatenate(probs), np.concatenate(ys)


def make_plots(cm, ids, names, out_dir):
    """混淆矩阵热图 + 逐类指标条形图（matplotlib，中文用雅黑）。"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except Exception as e:  # noqa: BLE001
        print("matplotlib 不可用，跳过绘图: %s" % e)
        return []
    for fp in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
        if os.path.exists(fp):
            font_manager.fontManager.addfont(fp)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=fp).get_name()
            break
    plt.rcParams["axes.unicode_minus"] = False
    paths = []

    # 归一化混淆矩阵
    cmn = cm.astype(np.float64) / np.maximum(cm.sum(1, keepdims=True), 1)
    n = len(ids)
    fig, ax = plt.subplots(figsize=(max(9, n * 0.52), max(8, n * 0.46)), dpi=140)
    im = ax.imshow(cmn, cmap="viridis", vmin=0, vmax=1)
    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(names, rotation=60, ha="right", fontsize=8)
    ax.set_yticklabels(names, fontsize=8)
    ax.set_xlabel("预测类别")
    ax.set_ylabel("真实类别")
    ax.set_title("混淆矩阵（按真实类别归一化）", fontsize=13)
    for i in range(n):
        for j in range(n):
            if cm[i, j] > 0:
                ax.text(j, i, int(cm[i, j]), ha="center", va="center", fontsize=6,
                        color="white" if cmn[i, j] < 0.55 else "black")
    fig.colorbar(im, fraction=0.036, pad=0.02)
    fig.tight_layout()
    p = os.path.join(out_dir, "confusion_matrix.png")
    fig.savefig(p)
    plt.close(fig)
    paths.append(p)

    # 逐类召回率
    rec = np.array([cm[i, i] / max(cm[i].sum(), 1) for i in range(n)])
    fig, ax = plt.subplots(figsize=(max(8, n * 0.42), 4.6), dpi=140)
    colors = ["#2DD4BF" if r >= 0.6 else ("#FBBF24" if r >= 0.3 else "#F87171") for r in rec]
    ax.barh(range(n), rec, color=colors)
    ax.set_yticks(range(n))
    ax.set_yticklabels(names, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("召回率")
    ax.set_title("各类别召回率（测试集）", fontsize=13)
    for i, r in enumerate(rec):
        ax.text(min(r + 0.01, 0.97), i, "%.2f" % r, va="center", fontsize=7)
    fig.tight_layout()
    p = os.path.join(out_dir, "per_class_recall.png")
    fig.savefig(p)
    plt.close(fig)
    paths.append(p)

    # 训练曲线
    return paths


def curve_plot(ckpt, out_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except Exception:
        return None
    for fp in [r"C:\Windows\Fonts\msyh.ttc"]:
        if os.path.exists(fp):
            font_manager.fontManager.addfont(fp)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=fp).get_name()
    ck = torch.load(ckpt, map_location="cpu")
    hist = ck.get("history", [])
    if not hist:
        return None
    ep = [h["epoch"] for h in hist]
    fig, ax1 = plt.subplots(figsize=(7.2, 4.2), dpi=140)
    ax1.plot(ep, [h["loss"] for h in hist], color="#38BDF8", label="训练损失")
    ax1.set_xlabel("epoch")
    ax1.set_ylabel("loss", color="#38BDF8")
    ax2 = ax1.twinx()
    ax2.plot(ep, [h["top1"] for h in hist], color="#2DD4BF", label="验证 Top-1")
    ax2.plot(ep, [h["top3"] for h in hist], color="#FBBF24", label="验证 Top-3")
    ax2.set_ylabel("准确率")
    ax2.set_ylim(0, 1)
    lines = ax1.get_lines() + ax2.get_lines()
    ax1.legend(lines, [l.get_label() for l in lines], loc="lower right", fontsize=8)
    ax1.set_title("训练过程", fontsize=13)
    fig.tight_layout()
    p = os.path.join(out_dir, "training_curve.png")
    fig.savefig(p)
    plt.close(fig)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default=os.path.join(common.RUNS, "main", "best.pt"))
    ap.add_argument("--split", default="test", choices=["train", "val", "test", "all"])
    ap.add_argument("--out", default="")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    out_dir = args.out or os.path.join(os.path.dirname(args.ckpt), "eval")
    os.makedirs(out_dir, exist_ok=True)
    device = args.device if torch.cuda.is_available() else "cpu"

    rows = M.read_dataset_csv()
    if args.split != "all":
        rows = [r for r in rows if r["split"] == args.split]
    ids, names = common.class_list()
    ck = torch.load(args.ckpt, map_location="cpu")
    ids = ck["classes"]
    tax = {c["id"]: c for c in common.load_taxonomy()["classes"]}
    names = [tax[i]["name"] for i in ids]

    print("评测 %d 张, %d 类, 设备 %s" % (len(rows), len(ids), device))
    probs, y = infer_ckpt(args.ckpt, rows, ids, color_norm=ck.get("color_norm", True),
                          device=device)

    from sklearn.metrics import (f1_score, precision_recall_fscore_support, top_k_accuracy_score)
    pred = probs.argmax(1)
    acc = float((pred == y).mean())
    top3 = float(top_k_accuracy_score(y, probs, k=min(3, len(ids)), labels=list(range(len(ids)))))
    macro_f1 = float(f1_score(y, pred, average="macro", labels=list(range(len(ids))), zero_division=0))
    w_f1 = float(f1_score(y, pred, average="weighted", labels=list(range(len(ids))), zero_division=0))
    p_c, r_c, f_c, s_c = precision_recall_fscore_support(
        y, pred, labels=list(range(len(ids))), zero_division=0)

    per_class = []
    for i, cid in enumerate(ids):
        per_class.append(dict(id=cid, name=names[i], support=int(s_c[i]),
                              precision=round(float(p_c[i]), 4),
                              recall=round(float(r_c[i]), 4), f1=round(float(f_c[i]), 4)))
    from sklearn.metrics import confusion_matrix
    cm = confusion_matrix(y, pred, labels=list(range(len(ids))))
    np.save(os.path.join(out_dir, "confusion_matrix.npy"), cm)
    np.save(os.path.join(out_dir, "probs.npy"), probs)
    np.save(os.path.join(out_dir, "labels.npy"), y)

    plots = make_plots(cm, ids, names, out_dir)
    cp = curve_plot(args.ckpt, out_dir)
    if cp:
        plots.append(cp)

    # 主要混淆对
    conf_pairs = []
    for i in range(len(ids)):
        for j in range(len(ids)):
            if i != j and cm[i, j] >= 2:
                conf_pairs.append(dict(true=names[i], pred=names[j], n=int(cm[i, j])))

    result = dict(
        split=args.split, n=len(rows), n_classes=len(ids), device=device,
        top1=round(acc, 4), top3=round(top3, 4), macro_f1=round(macro_f1, 4),
        weighted_f1=round(w_f1, 4),
        per_class=per_class,
        top_confusions=sorted(conf_pairs, key=lambda d: -d["n"])[:12],
        confusion_matrix=cm.tolist(),
        plots=[os.path.relpath(p, common.ROOT) for p in plots],
        ckpt=os.path.relpath(args.ckpt, common.ROOT),
    )
    common.save_json(result, os.path.join(out_dir, "eval_metrics.json"))

    print("=" * 60)
    print("Top-1 %.4f | Top-3 %.4f | 宏F1 %.4f | 加权F1 %.4f" % (acc, top3, macro_f1, w_f1))
    print("=" * 60)
    print("%-28s %6s %8s %8s %8s" % ("类别", "样本", "精确率", "召回率", "F1"))
    for d in per_class:
        print("%-28s %6d %8.2f %8.2f %8.2f" % (d["name"], d["support"], d["precision"],
                                               d["recall"], d["f1"]))
    if result["top_confusions"]:
        print("\n主要混淆:")
        for d in result["top_confusions"]:
            print("  %s -> %s : %d" % (d["true"], d["pred"], d["n"]))
    print("\n产物: %s" % out_dir)


if __name__ == "__main__":
    main()
