# -*- coding: utf-8 -*-
"""推理引擎：ONNX Runtime + 视觉/文字晚期融合。

GUI 与命令行都只依赖本模块，且不 import torch，便于 PyInstaller 打包。

模型目录结构::

    models/final/
      model.onnx        # 输入 image[1,3,S,S] -> prob[1,C], emb[1,512]
      classes.json      # 类别知识卡（顺序与模型输出一致）
      meta.json         # 预处理参数 / 融合系数 / 指标
      gallery/*.jpg     # 每类代表图（GUI 图鉴用）
"""
import os
import json
import time

import numpy as np
from PIL import Image, ImageOps

IMAGENET_MEAN = (0.48145466, 0.4578275, 0.40821073)
IMAGENET_STD = (0.26862954, 0.26130258, 0.27577711)


def gray_world(arr):
    """灰度世界白平衡（与训练一致）。arr: float32 HWC [0,255]。"""
    m = arr.reshape(-1, 3).mean(axis=0)
    m = np.maximum(m, 1e-3)
    g = float(m.mean())
    return np.clip(arr * (g / m), 0, 255)


def resource_path(rel=""):
    """兼容 PyInstaller 打包后的资源路径。"""
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, rel) if rel else base


def default_model_dir():
    """依次尝试：exe 同级 models/final -> 项目 models/final -> 用户目录。"""
    cands = []
    import sys
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        cands += [os.path.join(exe_dir, "models", "final"),
                  os.path.join(exe_dir, "_internal", "models", "final"),
                  os.path.join(resource_path(), "models", "final")]
    cands.append(os.path.join(resource_path(), "models", "final"))
    for folder in (".pathonova", ".slice_identify"):  # Preserve older user installations.
        cands.append(os.path.join(os.path.expanduser("~"), folder, "models", "final"))
    for c in cands:
        if c and os.path.exists(os.path.join(c, "model.onnx")):
            return c
    return cands[0]


class SliceRecognizer(object):
    """切片识别器。线程安全前提：同一实例不要跨线程并发调用 predict。"""

    def __init__(self, model_dir=None, providers=None, threads=0, verbose=False):
        import onnxruntime as ort
        self.model_dir = model_dir or default_model_dir()
        self.meta = json.load(open(os.path.join(self.model_dir, "meta.json"), encoding="utf-8"))
        self.classes = json.load(open(os.path.join(self.model_dir, "classes.json"), encoding="utf-8"))
        onnx_path = os.path.join(self.model_dir, self.meta.get("onnx_file", "model.onnx"))
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if threads and threads > 0:
            so.intra_op_num_threads = int(threads)
        else:
            so.intra_op_num_threads = max(1, (os.cpu_count() or 4))
        so.log_severity_level = 3
        self.sess = ort.InferenceSession(onnx_path, sess_options=so,
                                         providers=providers or ["CPUExecutionProvider"])
        self.input_name = self.sess.get_inputs()[0].name
        self.size = int(self.meta.get("input_size", 224))
        self.color_norm = bool(self.meta.get("color_norm", True))
        self.mean = np.array(self.meta.get("mean", IMAGENET_MEAN), dtype=np.float32)
        self.std = np.array(self.meta.get("std", IMAGENET_STD), dtype=np.float32)
        self.alpha = float(self.meta.get("alpha", 0.55))
        self.beta = float(self.meta.get("beta", 0.45))
        self.verbose = verbose
        self._warm()

    # ---------------- 预处理 ----------------
    def _prep(self, img):
        img = img.convert("RGB")
        w, h = img.size
        # 中心方形裁剪后缩放，避免非等比例拉伸
        if w != h:
            s = min(w, h)
            left = (w - s) // 2
            top = (h - s) // 2
            img = img.crop((left, top, left + s, top + s))
        img = img.resize((self.size, self.size), Image.BICUBIC)
        a = np.asarray(img, dtype=np.float32)
        if self.color_norm:
            a = gray_world(a)
        a = a / 255.0
        a = (a - self.mean) / self.std
        return np.transpose(a, (2, 0, 1))[None].astype(np.float32)

    def _run(self, batch):
        out = self.sess.run(None, {self.input_name: batch})
        # 兼容两种输出顺序：meta 指定名字
        names = [o.name for o in self.sess.get_outputs()]
        res = dict(zip(names, out))
        prob = res.get("prob")
        emb = res.get("emb")
        if prob is None:
            prob = out[0]
        return prob, emb

    def _warm(self):
        try:
            z = np.zeros((1, 3, self.size, self.size), dtype=np.float32)
            self._run(z)
        except Exception:
            pass

    # ---------------- 单图 ----------------
    def predict(self, img, topk=5, tta=True):
        if isinstance(img, str):
            img = Image.open(img)
        x = self._prep(img)
        t0 = time.time()
        p, emb = self._run(x)
        if tta:
            xf = x[:, :, :, ::-1].copy()
            p2, emb2 = self._run(np.ascontiguousarray(xf))
            p = (p + p2) / 2.0
            emb = (emb + emb2) / 2.0
        p = p[0].astype(np.float64)
        if p.sum() > 1.5:  # 若模型直接输出 logits 再兜底
            e = np.exp(p - p.max())
            p = e / e.sum()
        order = np.argsort(-p)[:max(1, topk)]
        out = []
        for i in order:
            c = self.classes[int(i)]
            out.append(dict(
                index=int(i), class_id=c["id"], name=c["name"], system=c["system"],
                prob=float(p[i]), definition=c.get("definition", ""),
                microscopy=c.get("microscopy", []), differential=c.get("differential", []),
                exam=c.get("exam", ""), slide_no=c.get("slide_no", []),
            ))
        return dict(top=out, probs=p.tolist(), elapsed_ms=(time.time() - t0) * 1000.0,
                    embedding=(emb[0] if emb is not None else None))

    # ---------------- 批量 ----------------
    def predict_paths(self, paths, topk=3, tta=True, progress=None):
        res = []
        for i, p in enumerate(paths):
            try:
                with Image.open(p) as im:
                    r = self.predict(im, topk=topk, tta=tta)
                r["path"] = p
                r["ok"] = True
            except Exception as e:  # noqa: BLE001
                r = dict(path=p, ok=False, error=str(e), top=[])
            res.append(r)
            if progress:
                progress(i + 1, len(paths))
        return res

    # ---------------- 可解释性：遮挡敏感度图 ----------------
    def occlusion_heatmap(self, img, target_index=None, grid=7, topk=1, tta=False):
        """把图像切成 grid×grid，逐块抹灰，看目标类别概率下降多少。"""
        img = img.convert("RGB")
        w, h = img.size
        s = min(w, h)
        img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
        base = self.predict(img, topk=topk, tta=tta)
        if target_index is None:
            target_index = base["top"][0]["index"]
        p0 = base["probs"][target_index]
        patch = s / float(grid)
        batch = []
        boxes = []
        for gy in range(grid):
            for gx in range(grid):
                x0, y0 = int(gx * patch), int(gy * patch)
                x1, y1 = int(min(s, x0 + patch)), int(min(s, y0 + patch))
                im2 = img.copy()
                region = Image.new("RGB", (x1 - x0, y1 - y0), (128, 128, 128))
                im2.paste(region, (x0, y0))
                batch.append(self._prep(im2))
                boxes.append((gx, gy))
        batch = np.concatenate(batch, 0)
        p_all, _ = self._run(batch)
        drops = p0 - p_all[:, target_index]
        drops = drops.reshape(grid, grid)
        if drops.max() > drops.min():
            drops = (drops - drops.min()) / (drops.max() - drops.min())
        return dict(grid=grid, heat=drops.tolist(), base_prob=float(p0),
                    target_index=int(target_index))

    # ---------------- 元信息 ----------------
    def info(self):
        return dict(model_dir=self.model_dir, meta=self.meta,
                    num_classes=len(self.classes), input_size=self.size,
                    color_norm=self.color_norm, alpha=self.alpha, beta=self.beta)
