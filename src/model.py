# -*- coding: utf-8 -*-
"""多模态切片识别模型：Chinese-CLIP 双塔 + 图像分类头 + 图文对齐锚点。

设计要点
--------
* 视觉塔：Chinese-CLIP ViT-B/16 图像编码器，输出 512 维联合嵌入。
* 文本塔：Chinese-CLIP 文本编码器，**冻结**，离线把每个类别的多条中文描述
  编码成文本锚点 T[C,d]（单位化）。它把病理术语的语义写进同一嵌入空间。
* 训练目标：三项联合
    1) CE(head(z), y)                    —— 判别式图像分类
    2) CE(z @ Tᵀ / τ, y)                 —— 图文对齐（zero-shot 式分类）
    3) 两项相加后用 label smoothing
* 推理：p = softmax(α·logits_head + β·logits_text)，即视觉与文字的晚期融合。
"""
import os
import json

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from torch.utils.data import Dataset

import common

CLIP_MEAN = (0.48145466, 0.4578275, 0.40821073)
CLIP_STD = (0.26862954, 0.26130258, 0.27577711)


# ---------------------------------------------------------------------------
# 预处理
# ---------------------------------------------------------------------------
def gray_world(img):
    """灰度世界白平衡，抵消不同显微镜/相机的色偏。

    在缩放到网络输入尺寸**之后**调用，既省时又与推理端保持一致。
    """
    a = np.asarray(img, dtype=np.float32)
    m = a.reshape(-1, 3).mean(axis=0)
    m = np.maximum(m, 1e-3)
    g = float(m.mean())
    a *= (g / m)
    np.clip(a, 0, 255, out=a)
    return Image.fromarray(a.astype(np.uint8))


def build_transforms(train, size=224, color_norm=True):
    import torchvision.transforms as T
    if train:
        ops = [
            T.RandomResizedCrop(size, scale=(0.55, 1.0), ratio=(0.75, 1.34),
                                interpolation=T.InterpolationMode.BICUBIC),
        ]
        if color_norm:
            ops.append(T.Lambda(gray_world))
        ops += [
            T.RandomHorizontalFlip(0.5),
            T.RandomVerticalFlip(0.2),
            T.RandomRotation(12, fill=(255, 255, 255)),
            T.ColorJitter(0.30, 0.30, 0.25, 0.06),
            T.ToTensor(),
            T.Normalize(CLIP_MEAN, CLIP_STD),
            T.RandomErasing(p=0.20, scale=(0.02, 0.12), ratio=(0.4, 2.5)),
        ]
        return T.Compose(ops)
    ops = [
        T.Resize(int(size * 1.14), interpolation=T.InterpolationMode.BICUBIC),
        T.CenterCrop(size),
    ]
    if color_norm:
        ops.append(T.Lambda(gray_world))
    ops += [
        T.ToTensor(),
        T.Normalize(CLIP_MEAN, CLIP_STD),
    ]
    return T.Compose(ops)


# ---------------------------------------------------------------------------
# 数据集
# ---------------------------------------------------------------------------
class SliceDataset(Dataset):
    def __init__(self, rows, class_to_idx, train=False, size=224, color_norm=True):
        self.rows = rows
        self.c2i = class_to_idx
        self.tf = build_transforms(train, size, color_norm)

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        p = os.path.join(common.RAW, r["rel"])
        with Image.open(p) as im:
            im = im.convert("RGB")
        x = self.tf(im)
        y = self.c2i[r["class_id"]]
        return x, y


def read_dataset_csv(only_labeled=True):
    import csv
    p = os.path.join(common.MANI, "dataset.csv")
    rows = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    if only_labeled:
        rows = [r for r in rows if r["class_id"]]
    return rows


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------
class SliceMultimodal(nn.Module):
    def __init__(self, clip, num_classes, text_anchors, alpha=0.5, beta=0.5, tau=0.07,
                 clip_model=None, train_mode="full"):
        super().__init__()
        self.clip = clip
        self.num_classes = num_classes
        self.register_buffer("text_anchors", text_anchors)   # [C, d] 单位化
        self.head = nn.Linear(text_anchors.shape[1], num_classes)
        self.alpha = alpha
        self.beta = beta
        self.tau = tau

    def image_embedding(self, pixel_values):
        z = self.clip.get_image_features(pixel_values=pixel_values)
        return F.normalize(z.float(), dim=-1)

    def forward(self, pixel_values):
        z = self.image_embedding(pixel_values)
        logits_head = self.head(z)
        sim = z @ self.text_anchors.t() / self.tau
        fused = self.alpha * logits_head + self.beta * sim
        return z, logits_head, sim, fused


def load_clip(local_dir=None, device="cuda"):
    from transformers import ChineseCLIPModel
    d = local_dir or common.CLIP_DIR
    model = ChineseCLIPModel.from_pretrained(d, local_files_only=True)
    model = model.to(device)
    return model


def freeze_clip(clip, unfreeze_blocks=0):
    """冻结全部，再按需解冻视觉塔最后若干 transformer block + 投影层。"""
    for p in clip.parameters():
        p.requires_grad = False
    vt = clip.vision_model
    if unfreeze_blocks > 0:
        layers = vt.encoder.layers
        n = len(layers)
        for layer in layers[max(0, n - unfreeze_blocks):]:
            for p in layer.parameters():
                p.requires_grad = True
        for p in vt.post_layernorm.parameters():
            p.requires_grad = True
        for name in ("pre_layrnorm", "embeddings"):
            pass
        # 视觉投影层也参与训练
        if hasattr(clip, "visual_projection"):
            for p in clip.visual_projection.parameters():
                p.requires_grad = True
    clip.eval()
    return clip


# ---------------------------------------------------------------------------
# 文本锚点
# ---------------------------------------------------------------------------
@torch.no_grad()
def build_text_anchors(clip, taxonomy, device="cuda", batch=16, cache=None):
    """把每类所有描述编码后取均值并单位化，得到 [C, d] 锚点矩阵。"""
    classes = taxonomy["classes"]
    if cache and os.path.exists(cache):
        arr = np.load(cache)
        if arr.shape[0] == len(classes):
            return torch.from_numpy(arr).float().to(device)
    from transformers import ChineseCLIPProcessor
    proc = ChineseCLIPProcessor.from_pretrained(common.CLIP_DIR, local_files_only=True)
    anchors = []
    clip.eval()
    for c in classes:
        texts = list(c["prompts"])
        zs = []
        for i in range(0, len(texts), batch):
            tk = proc(text=texts[i:i + batch], return_tensors="pt", padding=True,
                      truncation=True, max_length=52)
            tk = {k: v.to(device) for k, v in tk.items()}
            z = clip.get_text_features(**tk)
            zs.append(F.normalize(z.float(), dim=-1))
        z = torch.cat(zs, 0).mean(0)
        anchors.append(F.normalize(z, dim=-1))
    A = torch.stack(anchors, 0)
    if cache:
        np.save(cache, A.cpu().numpy())
    return A.to(device)
