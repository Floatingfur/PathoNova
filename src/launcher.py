# -*- coding: utf-8 -*-
"""打包入口：PyInstaller 从这里分析依赖。

职责：
1. 把 src 目录加入 sys.path，使 gui/inference 可作为顶层模块导入；
2. 安装全局异常钩子，把崩溃信息写到 exe 同级的 crash.log（GUI 无控制台）；
3. 启动 GUI。
"""
import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def _log_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(_HERE)


def _excepthook(exc_type, exc, tb):
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(os.path.join(_log_dir(), "crash.log"), "a", encoding="utf-8") as f:
            f.write("\n===== %s =====\n" % __import__("time").strftime("%Y-%m-%d %H:%M:%S"))
            f.write(text)
    except Exception:
        pass
    try:
        from PyQt5.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(None, "程序异常", "发生未处理错误，详情见 crash.log：\n\n%s"
                                 % str(exc)[:500])
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc, tb)


def _selftest(args):
    """无界面自检：加载模型并对给定图片推理，结果写入 exe 同级 selftest.txt。

    用法: PathoNova.exe --selftest 图片路径
    """
    out = os.path.join(_log_dir(), "selftest.txt")
    lines = []
    try:
        from inference import SliceRecognizer
        t0 = __import__("time").time()
        rec = SliceRecognizer()
        lines.append("model_dir=%s" % rec.model_dir)
        lines.append("classes=%d size=%d color_norm=%s" % (len(rec.classes), rec.size, rec.color_norm))
        lines.append("load_seconds=%.2f" % (__import__("time").time() - t0))
        img = args[0] if args else os.path.join(_log_dir(), "sample.jpg")
        if os.path.exists(img):
            r = rec.predict(img, topk=3, tta=True)
            lines.append("image=%s" % img)
            lines.append("elapsed_ms=%.0f" % r["elapsed_ms"])
            for i, t in enumerate(r["top"], 1):
                lines.append("  top%d %s %.4f" % (i, t["name"], t["prob"]))
        else:
            lines.append("image not found: %s" % img)
        lines.append("RESULT=OK")
    except Exception as e:  # noqa: BLE001
        lines.append("RESULT=FAIL %s" % e)
        lines.append(traceback.format_exc())
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return 0


def main():
    sys.excepthook = _excepthook
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        return _selftest(sys.argv[i + 1:])
    from gui.app import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main() or 0)
