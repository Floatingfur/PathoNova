# -*- coding: utf-8 -*-
"""推理与后台任务。

* :class:`MockRecognizer` —— 模型未就绪时的演示引擎，严格实现
  ``SliceRecognizer`` 的公开契约（predict / predict_paths / classes /
  info / occlusion_heatmap）。
* :class:`SafeRecognizer` —— 串行化推理调用，避免多个页面同时占用
  同一个 ONNX Session。
* QThread 任务：单图推理、批量推理、遮挡热力图、图鉴缩略图。
"""
import io
import os
import sys
import time
import hashlib
import threading

import numpy as np
from PIL import Image, ImageOps
from PyQt5.QtCore import QThread, pyqtSignal

from gui import (MODEL_DIR, ONNX_PATH, SRC_DIR, load_classes)

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


# ==========================================================================
# Mock 推理引擎
# ==========================================================================
class MockRecognizer(object):
    """模型未就绪时的演示实现。

    返回结构与 :class:`inference.SliceRecognizer.predict` 完全一致，
    概率由图像内容 hash 决定（同一张图结果稳定），便于演示与截图。
    """

    is_mock = True

    def __init__(self, classes=None, model_dir=None, simulate_delay=True):
        self.classes = classes if classes is not None else load_classes()
        self.model_dir = model_dir or MODEL_DIR
        self.size = 224
        self.color_norm = True
        self.alpha = 0.55
        self.beta = 0.45
        self.simulate_delay = simulate_delay
        self.single_delay = 0.32
        self.batch_delay = 0.07
        self.heat_delay = 0.75

    # ---------------- 内部 ----------------
    @staticmethod
    def _open(img):
        if isinstance(img, str):
            with Image.open(img) as handle:
                im = ImageOps.exif_transpose(handle)
                im = im.convert("RGB")
                im.load()
                return im
        if isinstance(img, Image.Image):
            return img.convert("RGB")
        if isinstance(img, (bytes, bytearray)):
            with Image.open(io.BytesIO(img)) as handle:
                im = ImageOps.exif_transpose(handle).convert("RGB")
                im.load()
                return im
        raise TypeError("不支持的图像类型: %r" % type(img))

    @staticmethod
    def _seed_of(im):
        small = im.convert("L").resize((32, 32), Image.BILINEAR)
        digest = hashlib.md5(np.asarray(small, dtype=np.uint8).tobytes()).digest()
        return int.from_bytes(digest[:8], "little")

    def _probs(self, im):
        rng = np.random.RandomState(self._seed_of(im) & 0x7FFFFFFF)
        count = max(1, len(self.classes))
        logits = rng.normal(0.0, 0.92, count)
        target = int(rng.randint(0, count))
        band = rng.rand()
        if band < 0.32:          # 高置信度：>= 0.7
            boost = rng.uniform(4.0, 6.0)
        elif band < 0.74:        # 中等置信度：0.4–0.7
            boost = rng.uniform(2.6, 4.0)
        else:                    # 低置信度：< 0.4（用于演示复核提示）
            boost = rng.uniform(1.0, 2.2)
        logits[target] += boost
        if count > 2:
            second = int(rng.randint(0, count))
            if second != target:
                logits[second] += rng.uniform(0.2, 1.1)
        logits -= logits.max()
        prob = np.exp(logits)
        prob /= prob.sum()
        return prob.astype(np.float64), target

    def _top(self, prob, topk):
        order = np.argsort(-prob)[:max(1, int(topk))]
        top = []
        for idx in order:
            i = int(idx)
            if self.classes and i < len(self.classes):
                card = self.classes[i]
                top.append(dict(
                    index=i,
                    class_id=card.get("id", ""),
                    name=card.get("name", ""),
                    system=card.get("system", ""),
                    prob=float(prob[i]),
                    definition=card.get("definition", ""),
                    microscopy=card.get("microscopy", []) or [],
                    differential=card.get("differential", []) or [],
                    exam=card.get("exam", ""),
                    slide_no=card.get("slide_no", []) or [],
                ))
            else:
                top.append(dict(index=i, class_id="", name="未知类别",
                                system="", prob=float(prob[i]),
                                definition="", microscopy=[], differential=[],
                                exam="", slide_no=[]))
        return top

    def _infer(self, im, topk, delay):
        t0 = time.time()
        if self.simulate_delay and delay > 0:
            time.sleep(delay)
        prob, _target = self._probs(im)
        return dict(top=self._top(prob, topk), probs=prob.tolist(),
                    elapsed_ms=(time.time() - t0) * 1000.0,
                    embedding=None, mock=True)

    # ---------------- 契约 ----------------
    def predict(self, img, topk=5, tta=True):
        im = self._open(img)
        return self._infer(im, topk, self.single_delay)

    def predict_paths(self, paths, topk=3, tta=True, progress=None):
        results = []
        total = len(paths)
        for i, path in enumerate(paths):
            try:
                im = self._open(path)
                res = self._infer(im, topk, self.batch_delay)
                res["path"] = path
                res["ok"] = True
            except Exception as exc:  # noqa: BLE001
                res = dict(path=path, ok=False, error=str(exc), top=[],
                           elapsed_ms=0.0, mock=True)
            results.append(res)
            if progress is not None:
                try:
                    progress(i + 1, total)
                except Exception:
                    pass
        return results

    def occlusion_heatmap(self, img, target_index=None, grid=7, topk=1, tta=False):
        im = self._open(img).convert("RGB")
        time.sleep(self.heat_delay if self.simulate_delay else 0.0)
        prob, _target = self._probs(im)
        if target_index is None:
            target_index = int(np.argmax(prob))
        target_index = int(target_index) % max(1, len(prob))
        base_prob = float(prob[target_index])

        grid = max(3, int(grid))
        work = im.resize((grid * 12, grid * 12), Image.BILINEAR)
        arr = np.asarray(work, dtype=np.float64)
        sat = arr.max(axis=2) - arr.min(axis=2)
        dark = 255.0 - arr.mean(axis=2)
        energy = 0.75 * sat / (sat.max() + 1e-6) + 0.55 * dark / (dark.max() + 1e-6)
        heat = energy.reshape(grid, 12, grid, 12).mean(axis=(1, 3))
        # 与真实遮挡图类似的平滑高关注区
        rng = np.random.RandomState(self._seed_of(im) & 0x7FFFFFFF)
        cy, cx = rng.uniform(1.0, grid - 1.0, size=2)
        sigma = rng.uniform(1.2, 2.1)
        yy, xx = np.mgrid[0:grid, 0:grid]
        blob = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * sigma * sigma)))
        heat = 0.55 * heat / (heat.max() + 1e-6) + 0.65 * blob
        heat = (heat - heat.min()) / (heat.max() - heat.min() + 1e-9)
        return dict(grid=grid, heat=np.round(heat, 4).tolist(),
                    base_prob=base_prob, target_index=int(target_index),
                    mock=True)

    def info(self):
        return dict(model_dir=self.model_dir, meta={}, num_classes=len(self.classes),
                    input_size=self.size, color_norm=True, alpha=self.alpha,
                    beta=self.beta, mock=True, backbone="Mock 演示引擎")


class SafeRecognizer(object):
    """串行化推理调用；其余属性透传给底层识别器。"""

    def __init__(self, impl):
        self.impl = impl
        self._lock = threading.Lock()
        self.is_mock = bool(getattr(impl, "is_mock", False))

    def __getattr__(self, item):
        return getattr(object.__getattribute__(self, "impl"), item)

    def predict(self, *args, **kwargs):
        with self._lock:
            return self.impl.predict(*args, **kwargs)

    def predict_paths(self, *args, **kwargs):
        with self._lock:
            return self.impl.predict_paths(*args, **kwargs)

    def occlusion_heatmap(self, *args, **kwargs):
        with self._lock:
            return self.impl.occlusion_heatmap(*args, **kwargs)

    def info(self):
        return self.impl.info()


def create_recognizer():
    """加载真实模型；失败时返回 Mock。返回 (recognizer, 状态说明或空串)。"""
    if not os.path.exists(ONNX_PATH):
        return (SafeRecognizer(MockRecognizer()),
                "未找到 models/final/model.onnx")
    try:
        from inference import SliceRecognizer
        impl = SliceRecognizer(model_dir=MODEL_DIR)
        return SafeRecognizer(impl), ""
    except Exception as exc:  # noqa: BLE001
        return (SafeRecognizer(MockRecognizer()),
                "模型加载失败：%s" % (exc,))


# ==========================================================================
# QThread 任务
# ==========================================================================
DIALOG_IMAGE = "图片文件 (*.jpg *.jpeg *.png *.bmp *.webp);;所有文件 (*.*)"


def open_pil(source):
    """source: ('path', str) / ('bytes', bytes)。返回 RGB PIL.Image。"""
    kind, value = source
    if kind == "path":
        with Image.open(value) as handle:
            return ImageOps.exif_transpose(handle).convert("RGB")
    with Image.open(io.BytesIO(value)) as handle:
        return ImageOps.exif_transpose(handle).convert("RGB")


class PredictWorker(QThread):
    """单张图片异步识别。"""

    result = pyqtSignal(int, object)
    failed = pyqtSignal(int, str)

    def __init__(self, recognizer, source, request_id=0, tta=True, parent=None):
        super(PredictWorker, self).__init__(parent)
        self.recognizer = recognizer
        self.source = source
        self.request_id = request_id
        self.tta = tta

    def run(self):
        try:
            im = open_pil(self.source)
            res = self.recognizer.predict(im, topk=5, tta=self.tta)
            self.result.emit(self.request_id, res)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.request_id, str(exc))


class BatchWorker(QThread):
    """批量识别：逐张返回结果，避免长时间无反馈。"""

    item_done = pyqtSignal(int, object)
    progress = pyqtSignal(int, int)
    all_done = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, recognizer, paths, topk=3, parent=None):
        super(BatchWorker, self).__init__(parent)
        self.recognizer = recognizer
        self.paths = list(paths)
        self.topk = topk

    def run(self):
        results = []
        total = len(self.paths)
        try:
            for index, path in enumerate(self.paths):
                if self.isInterruptionRequested():
                    break
                try:
                    im = open_pil(("path", path))
                    res = self.recognizer.predict(im, topk=self.topk, tta=True)
                    res["path"] = path
                    res["ok"] = True
                except Exception as exc:  # noqa: BLE001
                    res = dict(path=path, ok=False, error=str(exc), top=[],
                               elapsed_ms=0.0)
                results.append(res)
                self.item_done.emit(index, res)
                self.progress.emit(index + 1, total)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        finally:
            self.all_done.emit(results)


class HeatmapWorker(QThread):
    """遮挡敏感度热力图（耗时操作）。"""

    result = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, recognizer, source, target_index=None, parent=None):
        super(HeatmapWorker, self).__init__(parent)
        self.recognizer = recognizer
        self.source = source
        self.target_index = target_index

    def run(self):
        try:
            im = open_pil(self.source)
            heat = self.recognizer.occlusion_heatmap(
                im, target_index=self.target_index, grid=7, tta=False)
            self.result.emit(heat)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ThumbnailWorker(QThread):
    """图鉴缩略图异步加载（PIL 解码，结果以 JPEG bytes 送回主线程）。"""

    thumb = pyqtSignal(str, object)
    done = pyqtSignal()

    def __init__(self, items, size=460, parent=None):
        super(ThumbnailWorker, self).__init__(parent)
        self.items = list(items)
        self.size = size

    def run(self):
        for class_id, path in self.items:
            if self.isInterruptionRequested():
                break
            try:
                if not path or not os.path.exists(path):
                    continue
                with Image.open(path) as handle:
                    im = ImageOps.exif_transpose(handle).convert("RGB")
                    im.thumbnail((self.size, self.size), Image.LANCZOS)
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=87, optimize=True)
                self.thumb.emit(class_id, buf.getvalue())
            except Exception:
                continue
        self.done.emit()
