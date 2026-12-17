"""Build the public research-edition-style demo atlas/book from licensed demo images.

Only short teaching-point summaries required to explain UI candidates are copied
from the local study cards; no local course images, source lists, or private
indices are included. Demo images come exclusively from public/demo/credits.json.
"""
from pathlib import Path
import json
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
STUDY = REPO / "models" / "study"
DEMO = ROOT / "public" / "demo"

FILE_TO_LESION = {
    "gross_myocardial_infarction.jpg": ("myocardial_infarction", "gross"),
    "gross_renal_cell_carcinoma.jpg": ("renal_cell_carcinoma", "gross"),
    "gross_lipoma.jpg": ("lipoma", "gross"),
    "gross_pregnancy_luteoma.jpg": ("pregnancy_luteoma", "gross"),
    "gross_invasive_breast_carcinoma.jpg": ("medullary_breast_carcinoma", "gross"),
    "gross_medullary_breast_carcinoma.jpg": ("medullary_breast_carcinoma", "gross"),
    "micro_breast_cancer_he.jpg": ("invasive_breast_carcinoma", "micro"),
    "micro_liver_cholestasis_he.jpg": ("liver_cholestasis", "micro"),
    "micro_normal_ileum_he.jpg": ("normal", "micro"),
    "micro_renal_corpuscle_he.jpg": ("normal", "micro"),
    "micro_myocardial_infarction_he.jpg": ("myocardial_infarction", "micro"),
    "micro_lipoma_he.jpg": ("lipoma", "micro"),
}

CUSTOM_CARDS = {
    "medullary_breast_carcinoma": {
        "name": "乳腺髓样癌",
        "chapter": "第十四章 生殖系统和乳腺疾病",
        "aliases": ["乳腺髓样癌", "髓样癌"],
        "gross": [
            "肿瘤边界相对清楚，切面灰白至灰黄，质地中等偏软",
            "可伴出血、坏死或囊性变，确诊需结合组织学与免疫组化",
            "属于浸润性乳腺癌的特殊类型，治疗与预后判断需专科病理评估",
        ],
        "gross_pages": "",
        "gross_note": "演示教学要点：公开许可大体示例（来源标题 Medullary Carcinoma of the Breast, Mastectomy），不对应特定病例。",
        "micro": [],
        "micro_pages": "",
        "micro_note": "",
        "demo": True,
    },
    "pregnancy_luteoma": {
        "name": "妊娠黄体瘤",
        "chapter": "第十四章 生殖系统和乳腺疾病",
        "aliases": ["妊娠期黄体瘤", "妊娠黄体瘤病"],
        "gross": [
            "妊娠期卵巢多发或双侧实性结节，切面黄褐色至棕红色",
            "可伴囊性变、出血或坏死，边界相对清楚",
            "多数在分娩后自行消退；诊断需结合妊娠史",
        ],
        "gross_pages": "",
        "gross_note": "演示教学要点：本图为公开许可的大体标本示例，具体诊断以组织病理和临床资料为准。",
        "micro": [],
        "micro_pages": "",
        "micro_note": "",
        "demo": True,
    },
    "liver_cholestasis": {
        "name": "肝胆汁淤积",
        "chapter": "第十一章 消化系统疾病",
        "aliases": ["胆汁淤积", "淤胆"],
        "gross": [],
        "gross_pages": "",
        "gross_note": "",
        "micro": [
            "肝细胞胞质内可见黄褐色胆色素颗粒沉积，毛细胆管内可见胆栓",
            "可伴肝细胞肿胀、羽毛样变性及汇管区炎症",
            "常见于肝内外胆汁淤积；本图为 H&E 高倍示意，需结合临床与辅助染色",
        ],
        "micro_pages": "",
        "micro_note": "演示教学要点：本图为公开许可的组织学示例，不对应特定病例。",
        "demo": True,
    },
}


def main():
    credits = json.loads((DEMO / "credits.json").read_text(encoding="utf8"))
    source_book = json.loads((STUDY / "book.json").read_text(encoding="utf8"))
    micro_ids = [str(x) for x in __import__("numpy").load(STUDY / "micro.npz", allow_pickle=False)["ids"]]

    # Short teaching points for every candidate class the slice model can return.
    book = {}
    for key in micro_ids:
        card = source_book[key]
        book[key] = {
            "name": card["name"],
            "chapter": card["chapter"],
            "aliases": card.get("aliases", []),
            "gross": [],
            "gross_pages": "",
            "gross_note": "",
            "micro": card.get("micro", []),
            "micro_pages": "",
            "micro_note": card.get("micro_note", ""),
            "modelClass": True,
            "demo": True,
        }
    # Cards for the lesion classes represented in the public demo atlas.
    for key in ("myocardial_infarction", "lipoma", "invasive_breast_carcinoma", "renal_cell_carcinoma", "normal"):
        card = source_book[key]
        merged = dict(book.get(key, {}))
        merged.update({
            "name": card["name"],
            "chapter": card["chapter"],
            "aliases": card.get("aliases", []),
            "gross": card.get("gross", []),
            "gross_pages": card.get("gross_pages", ""),
            "gross_note": card.get("gross_note", ""),
            "micro": card.get("micro", []),
            "micro_pages": card.get("micro_pages", ""),
            "micro_note": card.get("micro_note", ""),
            "demo": True,
        })
        book[key] = merged
    book.update(CUSTOM_CARDS)

    rows = []
    missing = []
    order = {"gross": 0, "micro": 1}
    credits_sorted = sorted(
        enumerate(credits),
        key=lambda pair: (order.get(pair[1].get("kind"), 9), pair[0]),
    )
    for _, entry in credits_sorted:
        fname = entry["file"]
        if fname not in FILE_TO_LESION:
            continue
        if not (DEMO / fname).is_file():
            missing.append(fname)
            continue
        lesion, kind = FILE_TO_LESION[fname]
        card = book[lesion]
        rows.append({
            "i": len(rows),
            "id": lesion,
            "kind": kind,
            "file": fname,
            "url": "./demo/" + quote(fname),
            "thumb": "./demo/" + quote(entry.get("thumb", "thumbs/" + fname)),
            "name": card["name"],
            "source": "公开示例",
            "page": 0,
            "note": "",
            "split": "demo",
            "quiz": True,
        })
    used_ids = {row["id"] for row in rows}
    book = {k: v for k, v in book.items() if k in used_ids or k in micro_ids}
    (DEMO / "atlas.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    (DEMO / "book.json").write_text(json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    report = json.loads((STUDY / "report.json").read_text(encoding="utf8"))
    slim = {
        "version": report.get("version"),
        "evaluation": report.get("evaluation", {}),
        "models": {
            "micro": {"classes": report["models"]["micro"].get("classes")},
            "gross": {
                "classes": report["models"]["gross"].get("classes"),
                "single_group": report["models"]["gross"].get("single_group"),
            },
            "router": {"classes": report["models"]["router"].get("classes")},
        },
        "gross_update": {
            "added": report.get("gross_update", {}).get("added"),
            "diseases": report.get("gross_update", {}).get("diseases"),
            "missing": report.get("gross_update", {}).get("missing", []),
        },
        "previous_gross": report.get("previous_gross", {}),
    }
    (DEMO / "report.json").write_text(json.dumps(slim, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"demo atlas: {len(rows)} rows, {len(used_ids)} lesions; book cards: {len(book)}; missing: {missing}")


if __name__ == "__main__":
    main()
