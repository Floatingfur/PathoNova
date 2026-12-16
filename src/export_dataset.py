# -*- coding: utf-8 -*-
"""把 data/manifests/dataset.csv 物化为按类别整理的目录，便于直接给其他框架训练。

产物::
    data/processed/train/<class_id>_<中文名>/<原文件名>
    data/processed/val/...
    data/processed/test/...
    data/processed/README.md
    data/processed/manifest.csv

用法: python src/export_dataset.py [--copy]
  --copy：真实复制文件（默认），否则创建硬链接（同盘更快、不占额外空间）
"""
import os
import sys
import csv
import json
import shutil

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
MANI = os.path.join(ROOT, "data", "manifests")
OUT = os.path.join(ROOT, "data", "processed")


def safe(name):
    bad = '<>:"/\\|?*'
    for b in bad:
        name = name.replace(b, "_")
    return name.strip().rstrip(".")


def main():
    use_copy = "--copy" in sys.argv
    rows = list(csv.DictReader(open(os.path.join(MANI, "dataset.csv"), encoding="utf-8-sig")))
    tax = json.load(open(os.path.join(MANI, "taxonomy.json"), encoding="utf-8"))
    names = {c["id"]: c["name"] for c in tax["classes"]}

    # 清理上一次的产物，避免旧类别目录/旧文件残留导致重复计数
    for split in ("train", "val", "test"):
        d = os.path.join(OUT, split)
        if os.path.isdir(d):
            shutil.rmtree(d)

    n_ok, n_skip = 0, 0
    out_rows = []
    for r in rows:
        cid = r["class_id"]
        if not cid:
            continue
        dst_dir = os.path.join(OUT, r["split"], "%s_%s" % (cid, safe(names.get(cid, cid))))
        os.makedirs(dst_dir, exist_ok=True)
        src = os.path.join(RAW, r["rel"])
        base = safe(os.path.basename(r["rel"]))
        # 同名不同来源时加学生前缀，避免覆盖
        dst = os.path.join(dst_dir, base)
        if os.path.exists(dst):
            dst = os.path.join(dst_dir, "%s_%s" % (safe(r["student"]), base))
        try:
            if use_copy:
                shutil.copy2(src, dst)
            else:
                try:
                    os.link(src, dst)          # 硬链接：同盘零拷贝
                except OSError:
                    shutil.copy2(src, dst)
            n_ok += 1
        except Exception as e:  # noqa: BLE001
            n_skip += 1
            print("  跳过 %s: %s" % (r["rel"], e))
        out_rows.append(dict(rel=r["rel"], class_id=cid, class_name=names.get(cid, cid),
                             split=r["split"], student=r["student"], rule=r["rule"],
                             confidence=r["confidence"],
                             target=os.path.relpath(dst, OUT)))

    with open(os.path.join(OUT, "manifest.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    if not os.path.exists(os.path.join(OUT, "README.md")):
        with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as f:
            f.write("# 处理后的数据集\n\n"
                    "由 `src/export_dataset.py` 生成，目录即标签（ImageFolder 可直接读取）。\n\n"
                    "* `train/` `val/` `test/` 三份，按类别分层划分；\n"
                    "* 同一近重复簇不会被拆分到不同集合（已用 dHash 约束），避免泄漏；\n"
                    "* 文件为原始数据硬链接（`--copy` 则复制），不额外占用空间；\n"
                    "* 每个子目录名 = `<class_id>_<中文类名>`；\n"
                    "* 完整映射见 `manifest.csv`。\n")
    print("完成：%d 张（跳过 %d）-> %s" % (n_ok, n_skip, OUT))
    for split in ("train", "val", "test"):
        d = os.path.join(OUT, split)
        if os.path.isdir(d):
            n = sum(len(fs) for _, _, fs in os.walk(d))
            print("  %-5s %3d 类 %4d 张" % (split, len(os.listdir(d)), n))


if __name__ == "__main__":
    main()
