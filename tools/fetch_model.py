# -*- coding: utf-8 -*-
"""鲁棒的多线程分块下载器（用于拉取 Chinese-CLIP 权重）。

- 支持断点续传：若目标文件已有部分内容，只补下缺失区间
- 6 线程并发 Range 请求，每块独立重试，带低速检测
- 合并后校验字节数

用法: python tools/fetch_model.py
"""
import os
import sys
import time
import threading

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST_DIR = os.path.join(ROOT, "models", "chinese-clip-vit-base-patch16")
BASE = "https://hf-mirror.com/OFA-Sys/chinese-clip-vit-base-patch16/resolve/main/"
SMALL = ["config.json", "preprocessor_config.json", "vocab.txt", "README.md"]
BIG = "pytorch_model.bin"
TOTAL = 753177983
PARTS = 6

HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def fetch_small():
    os.makedirs(DST_DIR, exist_ok=True)
    for f in SMALL:
        p = os.path.join(DST_DIR, f)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            continue
        for attempt in range(5):
            try:
                r = requests.get(BASE + f, headers=HEAD, timeout=30)
                r.raise_for_status()
                with open(p, "wb") as fh:
                    fh.write(r.content)
                print("  %s %d bytes" % (f, len(r.content)))
                break
            except Exception as e:  # noqa: BLE001
                print("  %s 失败(%d): %s" % (f, attempt + 1, e))
                time.sleep(2)


def download_range(url, start, end, path, idx):
    """下载 [start, end] 区间到 path，支持续传。"""
    expect = end - start + 1
    for attempt in range(60):
        have = os.path.getsize(path) if os.path.exists(path) else 0
        if have >= expect:
            return True
        from_ = start + have
        try:
            with requests.get(url, headers=dict(HEAD, Range="bytes=%d-%d" % (from_, end)),
                              stream=True, timeout=(15, 60)) as r:
                r.raise_for_status()
                mode = "ab" if have else "wb"
                t0 = time.time()
                with open(path, mode) as fh:
                    for chunk in r.iter_content(262144):
                        if chunk:
                            fh.write(chunk)
                            # 低速检测
                            if time.time() - t0 > 45 and fh.tell() < have + 1500000:
                                raise IOError("too slow")
                got = os.path.getsize(path) - have
                if got > 0:
                    print("  part%d +%.1fMB (%.2f/%.2f MB)" % (
                        idx, got / 1048576, (start + os.path.getsize(path)) / 1048576,
                        (end + 1) / 1048576))
        except Exception as e:  # noqa: BLE001
            print("  part%d 重试 %d: %s" % (idx, attempt + 1, str(e)[:80]))
            time.sleep(1.5)
    return False


def main():
    fetch_small()
    dst = os.path.join(DST_DIR, BIG)
    url = BASE + BIG
    have = os.path.getsize(dst) if os.path.exists(dst) else 0
    print("已有 %.1f MB / %.1f MB" % (have / 1048576, TOTAL / 1048576))
    if have >= TOTAL:
        print("已完成")
        return
    remain = TOTAL - have
    step = (remain + PARTS - 1) // PARTS
    jobs = []
    for i in range(PARTS):
        a = have + i * step
        b = min(TOTAL - 1, a + step - 1)
        if a > b:
            continue
        jobs.append((a, b, os.path.join(DST_DIR, "part%d.bin" % i), i))
    print("分 %d 块下载 %.1f MB" % (len(jobs), remain / 1048576))
    threads = []
    for a, b, p, i in jobs:
        t = threading.Thread(target=download_range, args=(url, a, b, p, i), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()

    # 合并
    tmp = dst + ".merged"
    with open(tmp, "wb") as out:
        with open(dst, "rb") as f:
            out.write(f.read())
        for a, b, p, i in jobs:
            if not os.path.exists(p):
                print("!! 缺少分块 %d，未合并" % i)
                return
            with open(p, "rb") as f:
                out.write(f.read())
    size = os.path.getsize(tmp)
    print("合并后 %d 字节（期望 %d）" % (size, TOTAL))
    if size == TOTAL:
        os.replace(tmp, dst)
        for _, _, p, _ in jobs:
            os.remove(p)
        print("下载完成: %s" % dst)
    else:
        print("字节数不符，保留 %s 供排查" % tmp)


if __name__ == "__main__":
    main()
