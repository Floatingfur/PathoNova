# -*- coding: utf-8 -*-
"""把中文文件名映射为受控类别，生成数据集清单与划分。

规则优先级：教学切片编号 > 特异形态关键词 > 器官/系统关键词 > 排除（无法判定）

用法: python src/build_dataset.py
输出:
  data/manifests/dataset.csv      每张图的类别、规则、置信度、感知哈希、划分
  data/manifests/taxonomy.json    类别知识（由 taxonomy.py 导出）
  data/manifests/dataset_stats.json
  work/unmatched.csv              未能判定、需人工复核的清单
"""
import os
import re
import sys
import json
import csv
import random
import argparse
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from taxonomy import CLASSES, CLASS_BY_ID, SLIDE_NO, build_prompts  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
WORK = os.path.join(ROOT, "work")
MANI = os.path.join(ROOT, "data", "manifests")
os.makedirs(MANI, exist_ok=True)

# 规则表：顺序即优先级（越具体越靠前）
RULES = [
    ("gastric_signet_ring_carcinoma", ["印戒", "黏液湖", "粘液湖", "粘液癌", "黏液癌", "胃粘液", "胃黏液"]),
    ("papillary_thyroid_carcinoma", ["甲状腺", "乳头状癌", "毛玻璃", "核沟", "假包涵体", "乳头样", "乳头状结构"]),
    ("miliary_pulmonary_tuberculosis", ["结核", "粟粒", "朗汉斯", "郎罕", "干酪样", "上皮样细胞", "结节状病灶"]),
    ("bacillary_dysentery", ["痢疾", "菌痢", "假膜"]),
    ("lymph_node_metastatic_carcinoma", ["淋巴结转移", "转移性", "边缘窦", "淋巴结被膜", "淋巴结腺癌",
                                         "淋巴结癌", "淋巴瘤转移", "淋巴结间质", "淋巴结", "被膜", "滤泡"]),
    ("esophageal_squamous_cell_carcinoma", ["食管", "食道", "鳞状细胞癌", "鳞癌", "角化珠", "细胞间桥", "角化"]),
    ("gastric_adenocarcinoma", ["胃腺癌", "胃癌", "胃腺", "肠化生", "胃壁癌变", "胃粘膜癌", "胃黏膜癌",
                                "异形的腺体", "异型腺体"]),
    ("hepatocellular_carcinoma", ["肝细胞癌", "肝癌", "假腺腔样", "假腺样", "梁索", "梁状", "癌栓", "肝癌细胞"]),
    ("portal_cirrhosis", ["肝硬化", "假小叶", "纤维间隔", "小胆管", "细胆管", "胆管增生", "肝细胞再生",
                          "肝索紊乱", "结节性肝炎"]),
    ("liver_steatosis", ["脂肪变", "脂肪肝", "肝细胞脂肪", "气球样变", "肝细胞水肿", "脂滴"]),
    ("aortic_atherosclerosis", ["粥样硬化", "粥样斑块", "纤维帽", "泡沫细胞", "胆固醇结晶", "胆固醇晶体",
                                "粥糜样", "钙盐沉积", "钙化灶", "钙化颗粒", "内中外膜"]),
    ("chronic_gastric_ulcer", ["胃溃疡", "溃疡四层", "溃疡凹陷", "渗出层", "坏死层", "瘢痕层", "肉芽层",
                               "溃疡的底部", "溃疡底部", "瘢痕组织", "神经纤维球", "增殖性动脉内膜炎"]),
    ("lobular_pneumonia", ["小叶性肺炎", "细支气管", "细肺泡", "肺泡化脓", "化脓性炎症"]),
    ("lobar_pneumonia", ["大叶性肺炎", "肺泡间孔", "纤维素性炎", "肺泡"]),
    ("acute_suppurative_appendicitis", ["阑尾", "蜂窝织炎"]),
    ("myocardial_abscess", ["心肌脓肿"]),
    ("liver_abscess", ["肝脓肿", "脓肿灶", "脓肿病灶", "脓肿区", "脓肿", "脓细胞"]),
    ("chronic_lung_congestion", ["肺淤血", "心衰细胞", "肺水肿", "水肿液", "毛细血管淤血", "肺小静脉",
                                 "间质小静脉", "肺泡壁毛细血管"]),
    ("myocardial_infarction", ["心肌梗死", "梗死区", "非梗死"]),
    ("renal_anemic_infarct", ["肾贫血性梗死", "肾梗死", "贫血性梗死"]),
    ("rapidly_progressive_glomerulonephritis", ["急进性", "新月体"]),
    ("acute_proliferative_glomerulonephritis", ["急性弥漫性增生性", "急性肾小球肾炎", "系膜细胞增生",
                                                "肾小球体积增大", "肾小球增生", "血管内皮", "细胞增生"]),
    ("hypertensive_nephrosclerosis", ["高血压肾", "入球动脉", "入球小动脉", "肾细动脉", "细动脉硬化",
                                      "代偿性肥大", "萎缩肾小球", "萎缩肾小管", "萎缩的肾小球", "玻璃样变",
                                      "纤维化", "高血压", "萎缩性小球"]),
    ("granulation_tissue", ["肉芽组织", "新生毛细血管", "毛细血管扩张", "成纤维细胞", "纤维母细胞",
                            "肉芽毛细血管", "肉芽"]),
    ("invasive_breast_carcinoma", ["乳腺", "导管内癌", "乳腺癌"]),
    ("malignant_cell_atypia", ["恶性肿瘤", "恶性瘤细胞", "纤维肉瘤", "异型性", "核分裂", "分裂核", "核深染",
                               "瘤巨细胞", "多形性",
                               "瘤细胞", "恶性细胞", "异常核分裂", "病理性核分裂", "异形细胞", "异型",
                               "不对称", "不对成"]),
]

# 仅靠关键词无法判定、需排除的命名
EXCLUDE_KW = [
    ("风湿", "insufficient:仅3张，少于训练下限"),      # 风湿性心脏病样本不足
    ("中央静脉", "landmark"), ("汇管区", "landmark"), ("门管区", "landmark"),
    ("肝索", "landmark"), ("胃壁层次结构", "landmark"),
    ("三层", "landmark"), ("四层", "landmark"),
    ("癌非癌分界", "ambiguous-boundary"), ("分界", "ambiguous-boundary"),
    ("交界", "ambiguous-boundary"),
    ("浸润最深处", "ambiguous-invasion"), ("弥漫浸润", "ambiguous-invasion"),
    ("浸润到黏膜下层", "ambiguous-invasion"),
    ("肿瘤浸润", "ambiguous-invasion"),
    ("黏膜层", "landmark"), ("粘膜层", "landmark"), ("黏膜下层", "landmark"),
    ("粘膜下层", "landmark"), ("肌层", "landmark"), ("浆膜层", "landmark"),
    ("正常与癌组织", "ambiguous-boundary"),
    ("看图王", "noise"),
]

# 文件夹名 -> 兜底类别（仅在无其他规则命中时使用）
FOLDER_HINT = {
    "修复": "granulation_tissue",
}

# Keep source-specific filenames and grouping identifiers off the repository.
LOCAL_RULES = {}
_rules_path = os.path.join(WORK, "v1_local_rules.json")
if os.path.isfile(_rules_path):
    with open(_rules_path, encoding="utf-8-sig") as _stream:
        LOCAL_RULES = json.load(_stream)
    EXCLUDE_KW[:0] = [tuple(pair) for pair in LOCAL_RULES.get("exclude", [])]
    FOLDER_HINT.update(LOCAL_RULES.get("folder_hints", {}))

SLIDE_RE = re.compile(r"^0*(\d{1,3})(?![\d.])号?")
LONG_DIGITS = re.compile(r"\d{6,}")


def clean_stem(stem):
    s = stem
    s = LONG_DIGITS.sub(" ", s)          # 学号
    s = s.replace("_看图王", " ")
    s = re.sub(r"-\s*副本", " ", s)
    s = re.sub(r"[\.。]+$", "", s)
    s = s.strip()
    return s


def dhask(path, size=8):
    """差分感知哈希（64bit），用于近重复检测。"""
    try:
        from PIL import Image
        import numpy as np
        with Image.open(path) as im:
            im = im.convert("L").resize((size + 1, size), Image.BILINEAR)
            a = np.asarray(im, dtype=np.int16)
        diff = a[:, 1:] > a[:, :-1]
        bits = 0
        for v in diff.flatten():
            bits = (bits << 1) | int(v)
        return "%016x" % bits
    except Exception:
        return None


def classify(stem, folder):
    """返回 (class_id, rule, confidence) 或 (None, reason, 0)。"""
    s = clean_stem(stem)
    m = SLIDE_RE.match(s)
    if m:
        num = str(int(m.group(1)))
        if num in SLIDE_NO:
            return SLIDE_NO[num], "slide_no:%s" % num, 0.95
    for cls, kws in RULES:
        for kw in kws:
            if kw in s:
                conf = 0.85
                if kw in ("玻璃样变", "纤维化", "细胞增生", "癌栓", "转移性", "钙化灶"):
                    conf = 0.70
                return cls, "kw:%s" % kw, conf
    for kw, reason in EXCLUDE_KW:
        if kw in s:
            return None, "%s:%s" % (reason, kw), 0.0
    # 文件夹兜底
    for key, cls in FOLDER_HINT.items():
        if key in folder:
            return cls, "folder:%s" % key, 0.55
    return None, "unmatched", 0.0


def stratified_group_split(items, seed=2024, ratios=(0.70, 0.15, 0.15)):
    """按类别分层 + 近重复簇不跨集合的划分。"""
    rng = random.Random(seed)
    # 1) 近重复聚类（同类别内 dHash 汉明距离<=10 视为同簇）
    clusters = []
    for cls, arr in items.items():
        used = [False] * len(arr)
        for i in range(len(arr)):
            if used[i]:
                continue
            base = arr[i]
            grp = [base]
            used[i] = True
            for j in range(i + 1, len(arr)):
                if used[j]:
                    continue
                if hamming(base["dhash"], arr[j]["dhash"]) <= 10:
                    grp.append(arr[j])
                    used[j] = True
            clusters.append({"cls": cls, "members": grp})
    # 2) 每类内部按目标比例分配簇
    by_cls = defaultdict(list)
    for c in clusters:
        by_cls[c["cls"]].append(c)
    assign = {}
    for cls, cl in by_cls.items():
        rng.shuffle(cl)
        total = sum(len(c["members"]) for c in cl)
        tgt = [total * ratios[0], total * ratios[1], total * ratios[2]]
        cur = [0, 0, 0]
        # 大簇优先放入缺口最大的集合
        cl.sort(key=lambda c: -len(c["members"]))
        for c in cl:
            n = len(c["members"])
            gaps = [tgt[k] - cur[k] for k in range(3)]
            k = max(range(3), key=lambda i: gaps[i])
            cur[k] += n
            assign[id(c)] = ["train", "val", "test"][k]
    out = []
    for c in clusters:
        sp = assign[id(c)]
        for it in c["members"]:
            it["split"] = sp
            it["dup_cluster"] = "%s_%s" % (c["cls"], c["members"][0]["dhash"][:8])
            out.append(it)
    return out


def hamming(h1, h2):
    if not h1 or not h2:
        return 999
    return bin(int(h1, 16) ^ int(h2, 16)).count("1")


def main():
    ap = argparse.ArgumentParser(description="构建数据集清单与划分")
    ap.add_argument("--pin", default="",
                    help="固定的 rel->split 映射(json)；已存在的图沿用该划分，新图进 train。"
                         "用于新增数据后保持测试集不变、做公平对比。")
    args = ap.parse_args()
    recs = json.load(open(os.path.join(WORK, "file_index.json"), encoding="utf-8"))
    # 去掉完全重复的 keeper 之外的副本
    recs = [r for r in recs if r["is_dup_keeper"]]

    rows = []
    for r in recs:
        folder = os.path.dirname(r["rel"])
        cls, rule, conf = classify(r["stem"], folder)
        name = CLASS_BY_ID[cls]["name"] if cls else ""
        rows.append(dict(r, class_id=cls or "", class_name=name, rule=rule,
                         confidence=conf, dhash=dhask(os.path.join(RAW, r["rel"]))))

    labeled = [r for r in rows if r["class_id"]]
    unlabeled = [r for r in rows if not r["class_id"]]

    # 类别过少时剔除（<5 张无法训练）
    counts = Counter(r["class_id"] for r in labeled)
    MIN_N = 5
    dropped = {c: n for c, n in counts.items() if n < MIN_N}
    keep = [r for r in labeled if counts[r["class_id"]] >= MIN_N]
    dropped_rows = [r for r in labeled if counts[r["class_id"]] < MIN_N]
    for r in dropped_rows:
        r["class_id"] = ""
        r["class_name"] = ""
        r["rule"] = r["rule"] + "|too_few(%d)" % counts[r["rule"].split(":")[0]] if False else \
            r["rule"] + "|too_few"
        r["confidence"] = 0.0
    unlabeled += dropped_rows

    # 划分
    pinned = {}
    if args.pin and os.path.exists(args.pin):
        pinned = json.load(open(args.pin, encoding="utf-8"))
        n_old = sum(1 for r in keep if r["rel"] in pinned)
        n_new = len(keep) - n_old
        for r in keep:
            r["split"] = pinned.get(r["rel"], "train")
            r["dup_cluster"] = "%s_%s" % (r["class_id"], (r["dhash"] or "0" * 8)[:8])
        print("沿用固定划分 %s：旧图 %d 张（划分不变），新图 %d 张 -> train" % (
            args.pin, n_old, n_new))
    else:
        by_cls = defaultdict(list)
        for r in keep:
            by_cls[r["class_id"]].append(r)
        keep = stratified_group_split(by_cls)

    # 输出 dataset.csv
    cols = ["rel", "student", "filename", "class_id", "class_name", "system", "split",
            "dup_cluster", "rule", "confidence", "dhash", "width", "height", "bytes"]
    with open(os.path.join(MANI, "dataset.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in sorted(keep, key=lambda x: (x["class_id"], x["rel"])):
            out = {k: r.get(k, "") for k in cols}
            out["system"] = CLASS_BY_ID[r["class_id"]]["system"]
            w.writerow(out)

    with open(os.path.join(MANI, "unlabeled.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rel", "stem", "reason", "class_if_forced"])
        for r in sorted(unlabeled, key=lambda x: x["rel"]):
            w.writerow([r["rel"], r["stem"], r["rule"], r["class_name"]])

    # 统计
    stats = {
        "total_raw_readable": len(recs),
        "labeled": len(keep),
        "excluded": len(unlabeled),
        "num_classes": len({r["class_id"] for r in keep}),
        "classes": [],
        "excluded_reasons": dict(Counter(r["rule"].split(":")[0] for r in unlabeled)),
    }
    cls_rows = []
    for cls in CLASSES:
        arr = [r for r in keep if r["class_id"] == cls["id"]]
        if not arr:
            continue
        split_n = Counter(r["split"] for r in arr)
        students = len({r["student"] for r in arr})
        d = dict(id=cls["id"], name=cls["name"], system=cls["system"], total=len(arr),
                 train=split_n["train"], val=split_n["val"], test=split_n["test"],
                 students=students,
                 sources=dict(Counter(r["rule"].split(":")[0] for r in arr)))
        stats["classes"].append(d)
        cls_rows.append(d)
    stats["classes"].sort(key=lambda d: -d["total"])
    with open(os.path.join(MANI, "dataset_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    # taxonomy.json
    tax = {
        "version": 1,
        "description": "病理切片识别类别体系（%d 类）" % len(CLASSES),
        "slide_no_map": SLIDE_NO,
        "classes": [dict(
            id=c["id"], name=c["name"], en=c["en"], system=c["system"],
            definition=c["definition"], microscopy=c["microscopy"],
            differential=c["differential"], exam=c.get("exam", ""),
            slide_no=c["slide_no"], prompts=build_prompts(c),
        ) for c in CLASSES],
    }
    with open(os.path.join(MANI, "taxonomy.json"), "w", encoding="utf-8") as f:
        json.dump(tax, f, ensure_ascii=False, indent=2)

    # 控制台报告
    print("=" * 78)
    print("可读图片 %d -> 纳入训练 %d，排除 %d，类别 %d" % (
        len(recs), len(keep), len(unlabeled), len(stats["classes"])))
    print("=" * 78)
    print("%-38s %-10s %5s %5s %5s %5s %4s" % ("类别ID", "系统", "总", "train", "val", "test", "学生"))
    for d in stats["classes"]:
        print("%-38s %-10s %5d %5d %5d %5d %4d" % (
            d["id"], d["system"], d["total"], d["train"], d["val"], d["test"], d["students"]))
    if dropped:
        print("\n因样本不足(<%d)剔除: %s" % (MIN_N, dropped))
    print("\n排除原因统计: %s" % stats["excluded_reasons"])
    print("未判定样本 -> data/manifests/unlabeled.csv")


if __name__ == "__main__":
    main()
