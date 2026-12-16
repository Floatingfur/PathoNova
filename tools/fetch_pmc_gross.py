"""复现人工审核的大体标本白名单。默认联网复核权限，--offline 使用原始缓存。"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/gross_pmc"
CACHE = ROOT / "work/pmc"
BASE = "https://pmc-oa-opendata.s3.amazonaws.com/"
ORIGIN = "s3://pmc-oa-opendata/"
CREDIT = re.compile(r"copyright|reproduced|adapted|credit|permission|courtesy|provided by|"
                    r"from (?:ref|the (?:article|literature))|stock|reprinted|illustration|"
                    r"www\.|https?://|©|\[\d+\]", re.I)


def ensure(ok, why):
    if not ok:
        raise ValueError(why)


def xml_text(node):
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(data)
    temp.replace(path)


class Archive:
    def __init__(self, offline):
        self.offline = offline
        self.session = requests.Session()
        self.checked = {}

    def read(self, key, md5=None):
        # Recheck open-access status online each time, even with a local image cache.
        path = CACHE / key
        raw = path.read_bytes() if path.is_file() else None
        if self.offline:
            ensure(raw is not None, f"缓存缺失 {key}")
        elif not md5 or not raw or hashlib.md5(raw).hexdigest() != md5:
            for attempt in range(3):
                try:
                    response = self.session.get(BASE + key, timeout=(10, 45))
                    response.raise_for_status()
                    raw = response.content
                    break
                except requests.RequestException:
                    if attempt == 2:
                        raise
                    time.sleep(2 ** attempt)
            if md5:
                ensure(hashlib.md5(raw).hexdigest() == md5, f"下载校验失败 {key}")
            atomic_write(path, raw)
        if md5:
            ensure(hashlib.md5(raw).hexdigest() == md5, f"源文件已改变 {key}")
        return raw

    def verify(self, row):
        pid = row["pmcid"]
        ensure(re.fullmatch(r"PMC\d+", pid), "PMCID 无效")
        version = pid + ".1"
        prefix = version + "/"
        if pid not in self.checked:
            meta = json.loads(self.read(prefix + version + ".json"))
            ensure(meta["pmcid"] == pid and str(meta["version"]) == "1", "文章版本已变")
            ensure(meta["license_code"] == "CC BY" and meta["is_pmc_openaccess"]
                   and not meta["is_manuscript"] and not meta["is_retracted"], "许可或文章状态已变")
            key = prefix + version + ".xml"
            ensure(meta["xml_url"] == ORIGIN + key + "?md5=" + row["xml_md5"], "正文更新，需人工复核")
            root = ET.fromstring(self.read(key, row["xml_md5"]))
            self.checked[pid] = meta, root
        meta, root = self.checked[pid]
        ensure(row["doi"] == meta["doi"] and row["title"] == meta["title"], "来源信息不符")
        am = root.find("./front/article-meta")
        license_text = ET.tostring(am.find("permissions"), encoding="unicode")
        m = re.search(r"creativecommons.org/licenses/by/(\d\.\d)", license_text, re.I)
        ensure(m and not re.search("by-n|by-sa", license_text, re.I), "未找到单一 CC BY 授权")
        ensure(row["license"] == "CC BY " + m[1] and row["license_url"] ==
               f"https://creativecommons.org/licenses/by/{m[1]}/", "授权版本不符")
        names = [xml_text(n.find("given-names")) + " " + xml_text(n.find("surname"))
                 for n in am.findall("./contrib-group/contrib[@contrib-type='author']/name")]
        ensure(names and row["author"] == ", ".join(names), "署名不符")
        ensure(row.get("copyright", "") == xml_text(am.find("./permissions/copyright-statement")),
               "版权声明不符")
        figures = [node for node in root.iter("fig") if node.get("id") == row["fid"]]
        ensure(len(figures) == 1, "图号不符")
        figure = figures[0]
        ensure(not any(n.tag in ("permissions", "attrib", "license", "copyright-statement")
                       for n in figure.iter()), "图中有独立授权或来源，需人工复核")
        caption = xml_text(figure.find("caption"))
        ensure(caption and not CREDIT.search(caption), "图注提示可能有独立权属，需人工复核")
        graphics = figure.findall("graphic")
        ensure(len(graphics) == 1, "多幅图片，需人工复核")
        href = graphics[0].get("{http://www.w3.org/1999/xlink}href", "")
        name = row["file"]
        ensure(re.fullmatch(r"[\w.-]+\.(?:webp|jpe?g|png)", name, re.I) and
               name in {href + ext for ext in ("", ".jpg", ".jpeg", ".webp", ".png")}, "图像文件不符")
        key = prefix + name
        ensure(ORIGIN + key + "?md5=" + row["md5"] in meta["media_urls"]
               and row["image_url"] == BASE + key, "图片与原文附件不匹配")
        return self.read(key, row["md5"])


def reproduce(row, raw):
    path = (ROOT / row["path"]).resolve()
    ensure(path.parent == (DATA / "images").resolve() and path.suffix == ".jpg", "输出路径无效")
    with Image.open(io.BytesIO(raw)) as im:
        ensure(list(im.size) == row["original_size"], "原图尺寸不符")
        left, top, right, bottom = row["crop"]
        ensure(0 <= left < right <= im.width and 0 <= top < bottom <= im.height, "裁切越界")
        crop = im.convert("RGB").crop(row["crop"])
    crop.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    ensure(list(crop.size) == row["size"], "输出尺寸不符")
    data = io.BytesIO()
    crop.save(data, format="JPEG", quality=96, subsampling=0)
    jpg = data.getvalue()
    ensure(hashlib.sha256(jpg).hexdigest() == row["sha256"], "输出散列不符，请核对 Pillow 与 JPEG 编码器版本")
    if not path.exists() or path.read_bytes() != jpg:
        atomic_write(path, jpg)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="使用 work/pmc 的原始缓存复核与恢复")
    args = parser.parse_args()
    archive = Archive(args.offline)
    rows = json.loads((DATA / "pmc.json").read_bytes())
    labels = {r["id"] for r in json.loads((ROOT / "data/exam/exam.json").read_bytes()) if r["kind"] == "gross"}
    for row in rows:
        try:
            ensure(row["kind"] == "gross" and row["id"] in labels, "超出考试大体病名范围")
            reproduce(row, archive.verify(row))
        except Exception as e:
            raise RuntimeError(f'{row["pmcid"]} {row["fid"]} 复核失败，暂停导入') from e
    print(f"已核验 {len(rows)} 张图片，{len(archive.checked)} 篇原文，{len(set(r['id'] for r in rows))} 类")
    print(dict(Counter(r["license"] for r in rows)))


if __name__ == "__main__":
    main()
