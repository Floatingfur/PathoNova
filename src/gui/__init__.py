# -*- coding: utf-8 -*-
"""PathoNova · 星辰 · 病理读片室 · GUI 包。

本包只依赖 PyQt5 / Pillow / 标准库；模型推理由 :mod:`inference`
提供（模型未就绪时自动降级为 Mock 演示引擎，见 ``worker.py``）。

路径约定（与项目其余部分保持一致）::

    <project>/models/final/model.onnx     ONNX 模型（可能不存在）
    <project>/models/final/meta.json      指标 / 预处理参数
    <project>/models/final/gallery/*.jpg  图鉴代表图（可能不存在）
    <project>/data/manifests/taxonomy.json 26 类知识卡
"""
import os
import csv
import json
import sys

APP_NAME = "PathoNova · 星辰 · 病理读片室"
VERSION = "1.1"
WINDOW_TITLE = "%s v%s" % (APP_NAME, VERSION)
MODEL_DISPLAY_NAME = "SliceCLIP ViT-B/16"

GUI_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(GUI_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)
# PyInstaller(onordir) 下 __file__ 位于打包目录内，资源根目录应是 sys._MEIPASS
if getattr(sys, "frozen", False):
    PROJECT_ROOT = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
MANIFEST_DIR = os.path.join(DATA_DIR, "manifests")
RAW_DIR = os.path.join(DATA_DIR, "raw")
MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "final")
ONNX_PATH = os.path.join(MODEL_DIR, "model.onnx")
META_PATH = os.path.join(MODEL_DIR, "meta.json")
CLASSES_PATH = os.path.join(MODEL_DIR, "classes.json")
GALLERY_DIR = os.path.join(MODEL_DIR, "gallery")
TAXONOMY_PATH = os.path.join(MANIFEST_DIR, "taxonomy.json")
DATASET_CSV = os.path.join(MANIFEST_DIR, "dataset.csv")
DATASET_STATS = os.path.join(MANIFEST_DIR, "dataset_stats.json")

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

_taxonomy_cache = None
_meta_cache = None
_image_map_cache = None


def load_json(path, default=None):
    """读取 UTF-8 JSON，失败时返回 default。"""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def load_taxonomy():
    """读取类别知识卡（26 类）。返回 dict: version/description/classes。"""
    global _taxonomy_cache
    if _taxonomy_cache is not None:
        return _taxonomy_cache
    data = load_json(TAXONOMY_PATH, default=None) or {}
    classes = data.get("classes")
    if not classes and os.path.exists(CLASSES_PATH):
        classes = load_json(CLASSES_PATH, default=[]) or []
    _taxonomy_cache = {"version": data.get("version", 1),
                       "description": data.get("description", ""),
                       "classes": classes or []}
    return _taxonomy_cache


def load_classes():
    """类别知识卡列表（顺序即 Mock 输出顺序）。"""
    return load_taxonomy()["classes"]


def load_meta():
    """模型 meta.json；不存在返回 {}。"""
    global _meta_cache
    if _meta_cache is None:
        _meta_cache = load_json(META_PATH, default={}) or {}
    return _meta_cache


def _as_metric(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if 0.0 <= v <= 1.0:
            return v
    return None


def metric(key, meta=None):
    """读取 top1/top3/macro_f1。优先 eval 段，其次 best_val_top1。"""
    meta = load_meta() if meta is None else meta
    if not meta:
        return None
    ev = meta.get("eval") or {}
    for container in (ev, meta):
        val = _as_metric(container.get(key))
        if val is not None:
            return val
    if key == "top1":
        return _as_metric(meta.get("best_val_top1"))
    return None


def format_percent(value, digits=1, empty="--"):
    """0.873 -> '87.3%'；None -> '--'。"""
    if value is None:
        return empty
    try:
        return ("%." + str(digits) + "f%%") % (float(value) * 100.0)
    except Exception:
        return empty


def dataset_image_map():
    """class_id -> data/raw 下的一张样例图绝对路径（图鉴降级用，只读）。"""
    global _image_map_cache
    if _image_map_cache is not None:
        return _image_map_cache
    mapping = {}
    try:
        with open(DATASET_CSV, "r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                cid = (row.get("class_id") or "").strip()
                rel = (row.get("rel") or "").strip()
                if not cid or not rel or cid in mapping:
                    continue
                path = os.path.join(RAW_DIR, rel)
                if os.path.exists(path):
                    mapping[cid] = path
    except Exception:
        mapping = {}
    _image_map_cache = mapping
    return mapping


def gallery_image_path(class_id):
    """图鉴代表图路径：优先模型 gallery，其次数据集样图，最后 None。"""
    for ext in (".jpg", ".jpeg", ".png"):
        path = os.path.join(GALLERY_DIR, class_id + ext)
        if os.path.exists(path):
            return path
    return dataset_image_map().get(class_id)


def dataset_stats():
    """dataset_stats.json（不存在时返回空 dict）。"""
    return load_json(DATASET_STATS, default={}) or {}


def iter_image_files(folder):
    """递归收集目录下所有图片（按路径排序）。"""
    found = []
    if not folder or not os.path.isdir(folder):
        return found
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith(IMAGE_EXTS):
                found.append(os.path.join(root, name))
    return found
