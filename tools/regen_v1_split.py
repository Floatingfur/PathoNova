# -*- coding: utf-8 -*-
"""复现 v1 划分（615 张 / 15 位学生）并把结果固化为 work/split_v1.json。

目的：新增学生后，测试集必须保持与 v1 完全一致，才能公平比较
"加入新人数据" 是否提升准确率。

做法：把新学生从 file_index 中剔除，用与 build_dataset.py 完全相同的
分类规则 + 分层分组划分（同一随机种子）重算，得到 430/97/88。
"""
import os
import sys
import json
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import build_dataset as B  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
NEW_STUDENT = B.LOCAL_RULES.get("split_exclusion")


def main():
    if not NEW_STUDENT:
        raise SystemExit("请先在 work/v1_local_rules.json 设置 split_exclusion，再复现旧版划分。")
    recs = json.load(open(os.path.join(WORK, "file_index.json"), encoding="utf-8"))
    recs = [r for r in recs if r["is_dup_keeper"]]
    old = [r for r in recs if r["student"] != NEW_STUDENT]
    print("v1 样本数: %d" % len(old))

    rows = []
    for r in old:
        folder = os.path.dirname(r["rel"])
        cls, rule, conf = B.classify(r["stem"], folder)
        r = dict(r, class_id=cls or "", rule=rule, confidence=conf,
                 dhash=B.dhask(os.path.join(B.RAW, r["rel"])))
        rows.append(r)
    labeled = [r for r in rows if r["class_id"]]
    counts = Counter(r["class_id"] for r in labeled)
    keep = [r for r in labeled if counts[r["class_id"]] >= 5]
    print("v1 入集: %d, 类别 %d" % (len(keep), len(set(r["class_id"] for r in keep))))

    by_cls = {}
    for r in keep:
        by_cls.setdefault(r["class_id"], []).append(r)
    keep = B.stratified_group_split(by_cls)
    split_n = Counter(r["split"] for r in keep)
    print("划分: %s" % dict(split_n))
    if split_n["test"] != 88 or split_n["val"] != 97:
        print("!! 与 v1 记录不一致（期望 430/97/88），请检查规则或随机种子")
    out = {r["rel"]: r["split"] for r in keep}
    with open(os.path.join(WORK, "split_v1.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("已写出 work/split_v1.json（%d 条）" % len(out))


if __name__ == "__main__":
    main()
