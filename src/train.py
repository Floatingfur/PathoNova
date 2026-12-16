# -*- coding: utf-8 -*-
"""训练多模态切片识别模型。

用法示例:
  python src/train.py --exp main            # 用 dataset.csv 的 train/val 训练
  python src/train.py --exp final --train-on trainval --epochs-best 18
  python src/train.py --exp cv --cv 5       # 按学生分组的 5 折交叉验证

产物: runs/<exp>/best.pt, metrics.json, log.txt
"""
import os
import sys
import json
import time
import argparse
from collections import Counter, defaultdict

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, WeightedRandomSampler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import model as M  # noqa: E402


def make_loader(rows, c2i, train, bs, size, color_norm, workers=4):
    ds = M.SliceDataset(rows, c2i, train=train, size=size, color_norm=color_norm)
    if train:
        cnt = Counter(r["class_id"] for r in rows)
        w = [1.0 / cnt[r["class_id"]] for r in rows]
        sampler = WeightedRandomSampler(w, num_samples=len(rows), replacement=True)
        return DataLoader(ds, batch_size=bs, sampler=sampler, num_workers=workers,
                          drop_last=len(rows) > bs, pin_memory=False,
                          persistent_workers=workers > 0)
    return DataLoader(ds, batch_size=bs, shuffle=False, num_workers=workers,
                      pin_memory=False, persistent_workers=workers > 0)


@torch.no_grad()
def evaluate(net, loader, device, tta=False):
    net.eval()
    all_logits, all_y = [], []
    for x, y in loader:
        x = x.to(device, non_blocking=True)
        with torch.cuda.amp.autocast(enabled=device == "cuda"):
            _, lh, ls, fused = net(x)
            logits = fused.float()
            if tta:
                _, lh2, ls2, fused2 = net(torch.flip(x, dims=[3]))
                a, b = net.alpha, net.beta
                logits = logits + (a * lh2.float() + b * ls2.float()) * (1.0 / (a + b))
                logits = logits / 2.0
        all_logits.append(logits.cpu())
        all_y.append(y)
    logits = torch.cat(all_logits)
    y = torch.cat(all_y)
    probs = F.softmax(logits, dim=1)
    return probs.numpy(), y.numpy()


def metrics_from_probs(probs, y, num_classes):
    from sklearn.metrics import f1_score, confusion_matrix
    pred = probs.argmax(1)
    acc = float((pred == y).mean())
    top3 = float(np.mean([y[i] in np.argsort(-probs[i])[:3] for i in range(len(y))]))
    macro_f1 = float(f1_score(y, pred, average="macro", labels=list(range(num_classes)),
                              zero_division=0))
    cm = confusion_matrix(y, pred, labels=list(range(num_classes)))
    return dict(top1=acc, top3=top3, macro_f1=macro_f1), cm


def train_one(rows_train, rows_val, c2i, ids, args, device, tag="", save_path=None,
              fixed_epochs=None, log=print):
    import model as MM
    clip = MM.load_clip(device=device)
    tax = common.load_taxonomy()
    anchors = MM.build_text_anchors(clip, tax, device=device,
                                    cache=os.path.join(common.MODELS, "text_anchors.npy"))
    net = MM.SliceMultimodal(clip, len(ids), anchors, alpha=args.alpha, beta=args.beta,
                             tau=args.tau).to(device)
    net.head = net.head.to(device)
    MM.freeze_clip(clip, unfreeze_blocks=0)

    tr_loader = make_loader(rows_train, c2i, True, args.bs, args.size, not args.no_color_norm, args.workers)
    va_loader = make_loader(rows_val, c2i, False, args.bs * 2, args.size, not args.no_color_norm, args.workers)

    # ---- 阶段一：只训练分类头（视觉塔冻结） ----
    head_params = list(net.head.parameters())
    opt = torch.optim.AdamW(head_params, lr=args.lr_head, weight_decay=0.0)
    for ep in range(args.warm_head):
        net.train()
        tot, nb = 0.0, 0
        for x, y in tr_loader:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            opt.zero_grad(set_to_none=True)
            with torch.cuda.amp.autocast(enabled=device == "cuda"):
                _, lh, ls, _ = net(x)
                loss = F.cross_entropy(lh, y, label_smoothing=0.05) + \
                    F.cross_entropy(ls, y, label_smoothing=0.05)
            loss.backward()
            opt.step()
            tot += float(loss)
            nb += 1
        log("  [%s] warm ep%d loss=%.4f" % (tag, ep + 1, tot / max(nb, 1)))

    # ---- 阶段二：解冻视觉塔末端 ----
    MM.freeze_clip(clip, unfreeze_blocks=args.unfreeze_blocks)
    backbone_params = [p for p in clip.parameters() if p.requires_grad]
    params = []
    if backbone_params:
        params.append({"params": backbone_params, "lr": args.lr_backbone, "weight_decay": 0.02})
    params.append({"params": head_params, "lr": args.lr_head, "weight_decay": 0.0})
    epochs = fixed_epochs or args.epochs
    steps = max(1, len(tr_loader) * epochs)
    opt = torch.optim.AdamW(params, lr=args.lr_backbone, weight_decay=0.02)
    max_lrs = []
    if backbone_params:
        max_lrs.append(args.lr_backbone * args.peak_mult)
    max_lrs.append(args.lr_head * args.peak_mult)
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=max_lrs, total_steps=steps, pct_start=0.25, anneal_strategy="cos")
    scaler = torch.cuda.amp.GradScaler(enabled=device == "cuda")

    best = -1.0
    best_state = None
    best_ep = 0
    hist = []
    patience = args.patience
    bad = 0
    for ep in range(epochs):
        net.train()
        t0 = time.time()
        tot, nb = 0.0, 0
        opt.zero_grad(set_to_none=True)
        for i, (x, y) in enumerate(tr_loader):
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with torch.cuda.amp.autocast(enabled=device == "cuda"):
                _, lh, ls, _ = net(x)
                loss = (F.cross_entropy(lh, y, label_smoothing=0.05) +
                        F.cross_entropy(ls, y, label_smoothing=0.05)) / args.accum
            scaler.scale(loss).backward()
            if (i + 1) % args.accum == 0:
                scaler.step(opt)
                scaler.update()
                opt.zero_grad(set_to_none=True)
                sched.step()
            tot += float(loss) * args.accum
            nb += 1
        if len(tr_loader) % args.accum != 0:
            scaler.step(opt)
            scaler.update()
            opt.zero_grad(set_to_none=True)
            sched.step()

        probs, yv = evaluate(net, va_loader, device)
        m, _ = metrics_from_probs(probs, yv, len(ids))
        hist.append(dict(epoch=ep + 1, loss=tot / max(nb, 1), **m))
        log("  [%s] ep%02d loss=%.4f val_top1=%.4f top3=%.4f f1=%.4f (%.0fs)" % (
            tag, ep + 1, tot / max(nb, 1), m["top1"], m["top3"], m["macro_f1"],
            time.time() - t0))
        if m["top1"] > best:
            best = m["top1"]
            best_ep = ep + 1
            best_state = {
                "vision": {k: v.detach().cpu().clone() for k, v in clip.vision_model.state_dict().items()},
                "visual_projection": {k: v.detach().cpu().clone()
                                      for k, v in clip.visual_projection.state_dict().items()},
                "head": {k: v.detach().cpu().clone() for k, v in net.head.state_dict().items()},
            }
            bad = 0
            # 边训边存最佳权重，避免进程中断丢失全部训练成果
            if save_path:
                try:
                    torch.save(_payload(ids, anchors, best_state, args, best, best_ep, hist), save_path)
                except Exception as e:  # noqa: BLE001
                    log("  [%s] 保存最佳权重失败: %s" % (tag, e))
        else:
            bad += 1
        if fixed_epochs is None and bad >= patience:
            log("  [%s] early stop @ ep%d (best ep%d %.4f)" % (tag, ep + 1, best_ep, best))
            break

    if save_path and best_state:
        torch.save(_payload(ids, anchors, best_state, args, best, best_ep, hist), save_path)
        log("  [%s] saved %s (best ep%d top1=%.4f)" % (tag, save_path, best_ep, best))
    return net, best, best_ep, hist


def _payload(ids, anchors, best_state, args, best, best_ep, hist):
    return {
        "classes": ids,
        "tex_anchors": anchors.detach().cpu(),
        "head": best_state["head"],
        "vision": best_state["vision"],
        "visual_projection": best_state["visual_projection"],
        "alpha": args.alpha, "beta": args.beta, "tau": args.tau,
        "size": args.size, "color_norm": not args.no_color_norm,
        "best_val_top1": best, "best_epoch": best_ep,
        "history": list(hist), "args": vars(args),
    }
def split_rows(rows, train_on="train"):
    tr = [r for r in rows if r["split"] == "train"]
    va = [r for r in rows if r["split"] == "val"]
    te = [r for r in rows if r["split"] == "test"]
    if train_on == "trainval":
        tr = tr + va
    elif train_on == "all":
        tr = tr + va + te
    return tr, va, te


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="main")
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--warm-head", type=int, default=3)
    ap.add_argument("--bs", type=int, default=24)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--size", type=int, default=224)
    ap.add_argument("--lr-backbone", type=float, default=2e-5)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--unfreeze-blocks", type=int, default=4)
    ap.add_argument("--peak-mult", type=float, default=6.0, help="OneCycle 峰值学习率倍数")
    ap.add_argument("--patience", type=int, default=8)
    ap.add_argument("--alpha", type=float, default=0.55)
    ap.add_argument("--beta", type=float, default=0.45)
    ap.add_argument("--tau", type=float, default=0.07)
    ap.add_argument("--seed", type=int, default=2024)
    ap.add_argument("--no-color-norm", action="store_true")
    ap.add_argument("--train-on", default="train", choices=["train", "trainval", "all"])
    ap.add_argument("--epochs-best", type=int, default=0, help="固定训练轮数（不做早停）")
    ap.add_argument("--cv", type=int, default=0, help="按学生分组做 K 折交叉验证")
    ap.add_argument("--cv-epochs", type=int, default=10)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    os.makedirs(os.path.join(common.RUNS, args.exp), exist_ok=True)
    log_path = os.path.join(common.RUNS, args.exp, "log.txt")
    tee = common.Tee(log_path)
    old = sys.stdout
    sys.stdout = tee

    def log(*a):
        print(*a)
        sys.stdout.flush()

    try:
        common.set_seed(args.seed)
        device = args.device if torch.cuda.is_available() else "cpu"
        rows = M.read_dataset_csv()
        ids, names = common.class_list()
        c2i = {c: i for i, c in enumerate(ids)}
        log("设备=%s 类别=%d 样本=%d" % (device, len(ids), len(rows)))
        if not args.no_color_norm:
            log("预处理: 灰度世界白平衡 + 随机裁剪/翻转/旋转/色彩抖动/随机擦除")

        if args.cv:
            run_cv(rows, ids, c2i, args, device, log)
            return

        tr, va, te = split_rows(rows, args.train_on)
        log("train=%d val=%d test=%d" % (len(tr), len(va), len(te)))
        save = os.path.join(common.RUNS, args.exp, "best.pt")
        net, best, best_ep, hist = train_one(
            tr, va, c2i, ids, args, device, tag=args.exp,
            save_path=save, fixed_epochs=args.epochs_best or None, log=log)
        common.save_json(dict(exp=args.exp, best_val_top1=best, best_epoch=best_ep,
                              history=hist, args=vars(args)),
                         os.path.join(common.RUNS, args.exp, "metrics.json"))
    finally:
        sys.stdout = old
        tee.close()


def run_cv(rows, ids, c2i, args, device, log):
    """按学生分组 K 折：同一学生的照片只会出现在训练或测试其中一侧。"""
    students = sorted({r["student"] for r in rows})
    rng = np.random.RandomState(7)
    rng.shuffle(students)
    folds = defaultdict(list)
    for i, s in enumerate(students):
        folds[i % args.cv].append(s)
    log("按学生分组 %d 折：%s" % (args.cv, {k: v for k, v in folds.items()}))
    all_probs, all_y, all_rows = [], [], []
    fold_metrics = []
    for k in range(args.cv):
        te_s = set(folds[k])
        va_s = set(folds[(k + 1) % args.cv])
        tr = [r for r in rows if r["student"] not in te_s and r["student"] not in va_s]
        va = [r for r in rows if r["student"] in va_s]
        te = [r for r in rows if r["student"] in te_s]
        log("---- fold %d/%d train=%d val=%d test=%d ----" % (k + 1, args.cv, len(tr), len(va), len(te)))
        common.set_seed(args.seed + k)
        net, best, best_ep, hist = train_one(
            tr, va, c2i, ids, args, device, tag="cv%d" % (k + 1),
            save_path=os.path.join(common.RUNS, args.exp, "fold%d.pt" % k),
            fixed_epochs=args.cv_epochs, log=log)
        tes = M.SliceDataset(te, c2i, False, args.size, not args.no_color_norm)
        te_loader = DataLoader(tes, batch_size=32, shuffle=False, num_workers=args.workers)
        probs, yv = evaluate(net, te_loader, device, tta=True)
        m, _ = metrics_from_probs(probs, yv, len(ids))
        log("  fold %d test: top1=%.4f top3=%.4f f1=%.4f" % (k + 1, m["top1"], m["top3"], m["macro_f1"]))
        fold_metrics.append(m)
        all_probs.append(probs)
        all_y.append(yv)
        all_rows += te
        del net
        torch.cuda.empty_cache()
    probs = np.concatenate(all_probs)
    y = np.concatenate(all_y)
    m, cm = metrics_from_probs(probs, y, len(ids))
    out = dict(folds={k: v for k, v in folds.items()}, folds_metrics=fold_metrics,
               pooled=m, classes=ids)
    common.save_json(out, os.path.join(common.RUNS, args.exp, "cv_metrics.json"))
    np.save(os.path.join(common.RUNS, args.exp, "cv_probs.npy"), probs)
    np.save(os.path.join(common.RUNS, args.exp, "cv_labels.npy"), y)
    with open(os.path.join(common.RUNS, args.exp, "cv_rows.json"), "w", encoding="utf-8") as f:
        json.dump(all_rows, f, ensure_ascii=False)
    log("==== 学生分组交叉验证汇总 ====")
    log("pooled top1=%.4f top3=%.4f macro_f1=%.4f" % (m["top1"], m["top3"], m["macro_f1"]))
    for i, fm in enumerate(fold_metrics):
        log("  fold%d top1=%.4f f1=%.4f" % (i + 1, fm["top1"], fm["macro_f1"]))


if __name__ == "__main__":
    main()
