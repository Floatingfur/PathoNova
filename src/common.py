# -*- coding: utf-8 -*-
"""公共工具：路径、随机种子、IO、类别表。"""
import os
import sys
import json
import random

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
MANI = os.path.join(DATA, "manifests")
MODELS = os.path.join(ROOT, "models")
WORK = os.path.join(ROOT, "work")
RUNS = os.path.join(ROOT, "runs")
for _d in (WORK, RUNS):
    os.makedirs(_d, exist_ok=True)

CLIP_DIR = os.path.join(MODELS, "chinese-clip-vit-base-patch16")


def set_seed(seed=2024):
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    import torch
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def load_taxonomy():
    return load_json(os.path.join(MANI, "taxonomy.json"))


def class_list():
    """返回 (ids, names)，顺序固定，供模型输出层使用。"""
    tax = load_taxonomy()
    return [c["id"] for c in tax["classes"]], [c["name"] for c in tax["classes"]]


class Tee(object):
    """同时输出到控制台和文件。"""

    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8")
        self.stdout = sys.stdout

    def write(self, s):
        self.stdout.write(s)
        self.f.write(s)

    def flush(self):
        self.stdout.flush()
        self.f.flush()

    def close(self):
        self.f.close()
