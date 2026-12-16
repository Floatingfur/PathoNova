# -*- coding: utf-8 -*-
"""扫描 raw 目录：盘点文件、尺寸、重复、命名，输出盘点报告。

用法: python src/audit_raw.py
输出: work/file_index.json, work/file_index.csv, work/all_names.txt
"""
import os
import sys
import json
import csv
import hashlib
import io

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
WORK = os.path.join(ROOT, "work")
os.makedirs(WORK, exist_ok=True)

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def md5_of(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def image_info(path):
    """用 PIL 读取尺寸；失败返回 None（损坏/非图片）。"""
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            return im.size
    except Exception as e:  # noqa: BLE001
        return None


def main():
    records = []
    bad = []
    for dirpath, dirnames, filenames in os.walk(RAW):
        dirnames.sort()
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            ext = os.path.splitext(fn)[1].lower()
            rel = os.path.relpath(full, RAW)
            parts = rel.split(os.sep)
            student = parts[0]
            if ext == ".dat":
                bad.append({"rel": rel, "reason": "non-image (.dat)"})
                continue
            if ext not in IMG_EXT:
                bad.append({"rel": rel, "reason": "unsupported ext %s" % ext})
                continue
            size = image_info(full)
            rec = {
                "rel": rel,
                "student": student,
                "filename": fn,
                "stem": os.path.splitext(fn)[0],
                "ext": ext,
                "bytes": os.path.getsize(full),
                "md5": md5_of(full),
                "width": size[0] if size else None,
                "height": size[1] if size else None,
            }
            if size is None:
                bad.append({"rel": rel, "reason": "corrupt / unreadable"})
                continue
            records.append(rec)

    # 完全重复（md5 相同）
    by_md5 = {}
    for r in records:
        by_md5.setdefault(r["md5"], []).append(r["rel"])
    dup_groups = {k: v for k, v in by_md5.items() if len(v) > 1}
    for r in records:
        r["dup_group_size"] = len(by_md5[r["md5"]])
        r["is_dup_keeper"] = by_md5[r["md5"]][0] == r["rel"]

    with open(os.path.join(WORK, "file_index.json"), "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
    with open(os.path.join(WORK, "all_names.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(r["rel"] for r in records))

    cols = ["rel", "student", "filename", "stem", "ext", "bytes", "md5",
            "width", "height", "dup_group_size", "is_dup_keeper"]
    with open(os.path.join(WORK, "file_index.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in records:
            w.writerow({k: r[k] for k in cols})

    # ---------- 报告 ----------
    sizes = [(r["width"], r["height"]) for r in records if r["width"]]
    uniq = sorted(set(sizes))
    print("图片总数(可读): %d" % len(records))
    print("损坏/非图片: %d" % len(bad))
    for b in bad:
        print("   ! %s -> %s" % (b["rel"], b["reason"]))
    print("完全重复组: %d 组, 涉及 %d 张, 可省 %d 张" % (
        len(dup_groups), sum(len(v) for v in dup_groups.values()),
        sum(len(v) - 1 for v in dup_groups.values())))
    print("唯一图片: %d" % len(by_md5))
    if uniq:
        uniq.sort(key=lambda t: t[0] * t[1])
        print("尺寸种类: %d 种" % len(uniq))
        for s in uniq[:6]:
            print("  最小 %dx%d" % s)
        for s in uniq[-6:]:
            print("  最大 %dx%d" % s)
        from collections import Counter
        c = Counter(sizes).most_common(8)
        print("最常见尺寸:")
        for s, n in c:
            print("  %dx%d  x%d" % (s[0], s[1], n))
        small = [r for r in records if r["width"] and min(r["width"], r["height"]) < 300]
        print("短边<300px 的低质图: %d" % len(small))
    per_student = {}
    for r in records:
        per_student.setdefault(r["student"], []).append(r)
    print("学生文件夹 %d 个:" % len(per_student))
    for k in sorted(per_student):
        v = per_student[k]
        print("  %-22s %3d 张 (%d 唯一)" % (k, len(v), len(set(x["md5"] for x in v))))
    print("总大小: %.1f MB" % (sum(r["bytes"] for r in records) / 1048576))


if __name__ == "__main__":
    main()
