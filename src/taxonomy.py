# -*- coding: utf-8 -*-
"""病理切片类别体系（单一事实来源）。

本文件同时服务三件事：
1. 训练阶段：把中文文件名映射到受控类别；生成"文字模态"提示语。
2. 推理阶段：类别知识卡（定义 / 镜下特征 / 鉴别诊断）随 exe 一起分发。
3. 文档：导出 taxonomy.json 供复核。

类别按"教学切片标本"粒度定义：一个类 = 一张标准病理教学切片上的病变实体。
遵循 2023 版《病理学》教材常见标本编号，slide_no 用于解析"56号大叶性肺炎"这类命名。
"""

import json
from pathlib import Path

# The text used for training the legacy model is a local data dependency.
_rules = Path(__file__).resolve().parents[1] / 'data' / 'private_rules' / 'taxonomy.json'
if not _rules.is_file():
    raise FileNotFoundError('请先准备本地类别和提示词资料 data/private_rules/taxonomy.json')
_config = json.loads(_rules.read_text(encoding='utf-8-sig'))
CLASSES = _config['CLASSES']
SLIDE_NO = _config['SLIDE_NO']


# 注意：文件名->类别的映射规则在 src/build_dataset.py 中维护（唯一实现），
# 此处不再重复，避免两处规则漂移。

# ---------------------------------------------------------------------------
# 文本模态：为每个类别生成 CLIP 训练提示语
# ---------------------------------------------------------------------------
def build_prompts(c):
    """生成 6-10 条短中文提示语，供文本编码器使用（长度需 < 52 token）。"""
    out = [
        "%s的病理切片" % c["name"],
        "H&E 染色的%s显微镜图像" % c["name"],
        "%s，镜下可见%s" % (c["name"], c["microscopy"][0]),
        "%s，%s" % (c["system"], c["name"]),
        "显微镜下观察到的%s" % c["name"],
    ]
    for f in c["microscopy"][:3]:
        out.append("%s，%s" % (c["name"], f))
    if c.get("exam"):
        out.append("%s：%s" % (c["name"], c["exam"][:30]))
    return out


CLASS_BY_ID = {c["id"]: c for c in CLASSES}
ORDERED_IDS = [c["id"] for c in CLASSES]


def main():
    import json
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "data", "manifests")
    os.makedirs(out_dir, exist_ok=True)
    data = {
        "version": 1,
        "description": "病理切片识别类别体系：%d 个病变类别" % len(CLASSES),
        "slide_no_map": SLIDE_NO,
        "classes": [
            dict(
                id=c["id"], name=c["name"], en=c["en"], system=c["system"],
                definition=c["definition"], microscopy=c["microscopy"],
                differential=c["differential"], exam=c.get("exam", ""),
                slide_no=c["slide_no"], prompts=build_prompts(c),
            )
            for c in CLASSES
        ],
    }
    p = os.path.join(out_dir, "taxonomy.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("写出 %s（%d 类）" % (p, len(CLASSES)))
    for c in CLASSES:
        print("  %-42s %-12s %s" % (c["id"], c["system"], c["name"]))


if __name__ == "__main__":
    main()
