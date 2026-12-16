# -*- coding: utf-8 -*-
"""主窗口与启动入口。

启动方式（cwd 必须是 ``src``）::

    & "../.venv_app/Scripts/python.exe" -m gui.app

模型 ``models/final/model.onnx`` 不存在时自动进入 Mock 演示模式。
"""
import os
import sys
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from PyQt5.QtCore import QTimer, Qt, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout,
                             QLabel, QMainWindow, QStackedWidget, QStatusBar,
                             QVBoxLayout, QWidget)

from gui import (APP_NAME, MODEL_DISPLAY_NAME, VERSION, WINDOW_TITLE,
                 format_percent, load_classes, load_meta, metric, theme, widgets)
from gui.pages import AboutPage, BatchPage, GalleryPage, SinglePage
from gui.worker import create_recognizer


def configure_qt():
    """必须在 QApplication 创建之前调用。"""
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)


# ==========================================================================
# 侧栏
# ==========================================================================
class Sidebar(QWidget):
    nav_requested = pyqtSignal(int)

    NAV_ITEMS = [
        ("单张识别", "single"),
        ("批量识别", "batch"),
        ("类别图鉴", "gallery"),
        ("关于系统", "about"),
    ]

    def __init__(self, recognizer, mock_reason="", parent=None):
        super(Sidebar, self).__init__(parent)
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(220)
        self.recognizer = recognizer
        self.mock = bool(getattr(recognizer, "is_mock", False))
        self.mock_reason = mock_reason

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 22, 16, 16)
        root.setSpacing(0)

        # ---- Logo ----
        logo_row = QHBoxLayout()
        logo_row.setContentsMargins(0, 0, 0, 0)
        logo_row.setSpacing(10)
        logo = widgets.LogoWidget(38)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(2)
        title = QLabel("病理切片智能识别")
        title.setObjectName("appTitle")
        subtitle = QLabel("Pathology Slide AI")
        subtitle.setObjectName("appSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        logo_row.addWidget(logo)
        logo_row.addLayout(titles, 1)
        root.addLayout(logo_row)
        root.addSpacing(26)

        nav_title = QLabel("功能导航")
        nav_title.setObjectName("navSection")
        nav_title.setContentsMargins(12, 0, 0, 0)
        root.addWidget(nav_title)
        root.addSpacing(8)

        self.buttons = []
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for index, (text, kind) in enumerate(self.NAV_ITEMS):
            button = widgets.NavButton(text, kind)
            self.group.addButton(button, index)
            self.buttons.append(button)
            button.clicked.connect(
                lambda checked=False, i=index: self.nav_requested.emit(i))
            root.addWidget(button)
            root.addSpacing(4)

        root.addStretch(1)
        root.addWidget(self._build_model_card())
        root.addSpacing(10)
        version = QLabel("v%s · 病理教学辅助" % VERSION)
        version.setAlignment(Qt.AlignCenter)
        version.setStyleSheet(
            "color:%s; font-size:9px; background:transparent;" % theme.FAINT)
        root.addWidget(version)

    def _build_model_card(self):
        classes = getattr(self.recognizer, "classes", None) or load_classes()
        num_classes = len(classes) if classes else len(load_classes())
        meta = load_meta()
        top1 = metric("top1", meta)
        card = QFrame()
        card.setObjectName("modelCard")
        if self.mock_reason:
            card.setToolTip(self.mock_reason)
        v = QVBoxLayout(card)
        v.setContentsMargins(13, 12, 13, 12)
        v.setSpacing(7)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(6)
        dot = QLabel("●")
        color = theme.ACCENT if not self.mock else theme.WARN
        dot.setStyleSheet("color:%s; font-size:11px; background:transparent;" % color)
        caption = QLabel("模型状态")
        caption.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.MUTED)
        state = QLabel("未就绪" if self.mock else "已就绪")
        state.setStyleSheet(
            "color:%s; font-size:10px; font-weight:bold; background:transparent;"
            % color)
        status_row.addWidget(dot)
        status_row.addWidget(caption)
        status_row.addStretch(1)
        status_row.addWidget(state)
        v.addLayout(status_row)

        v.addWidget(self._info_row("类别数", str(num_classes), theme.TEXT))
        acc_text = format_percent(top1)
        v.addWidget(self._info_row("验证集准确率", acc_text,
                                   theme.ACCENT if top1 is not None else theme.MUTED))
        v.addWidget(self._info_row("模型架构", MODEL_DISPLAY_NAME, theme.TEXT, small=True))
        if self.mock:
            tip = QLabel("Mock 演示模式")
            tip.setStyleSheet(
                "color:%s; font-size:9px; background:transparent;" % theme.WARN)
            v.addWidget(tip)
        return card

    @staticmethod
    def _info_row(caption, value, color, small=False):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        cap = QLabel(caption)
        cap.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.MUTED)
        val = QLabel(str(value))
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val.setStyleSheet(
            "color:%s; font-size:%dpx; font-weight:%s; background:transparent;"
            % (color, 10 if small else 12, "normal" if small else "bold"))
        h.addWidget(cap)
        h.addStretch(1)
        h.addWidget(val)
        return row

    def select(self, index):
        if 0 <= index < len(self.buttons):
            self.buttons[index].setChecked(True)


# ==========================================================================
# 主窗口
# ==========================================================================
class MainWindow(QMainWindow):
    def __init__(self, recognizer=None, mock_reason="", parent=None):
        super(MainWindow, self).__init__(parent)
        if recognizer is None:
            recognizer, detected_reason = create_recognizer()
            mock_reason = mock_reason or detected_reason
        self.recognizer = recognizer
        self.mock = bool(getattr(recognizer, "is_mock", False))
        self.mock_reason = mock_reason
        self._busy_pages = set()
        self._hint_token = 0

        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1280, 820)
        self.setMinimumSize(1080, 700)
        try:
            self.setWindowIcon(widgets.make_app_icon(64))
        except Exception:
            pass

        central = QWidget()
        central.setObjectName("content")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar(recognizer, mock_reason)
        self.sidebar.nav_requested.connect(self.switch_page)
        root.addWidget(self.sidebar)

        content = QWidget()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.stack = QStackedWidget()
        content_layout.addWidget(self.stack, 1)
        root.addWidget(content, 1)
        self.setCentralWidget(central)

        self.single_page = SinglePage(recognizer)
        self.batch_page = BatchPage(recognizer)
        self.gallery_page = GalleryPage(recognizer)
        self.about_page = AboutPage(recognizer)
        self.pages = [self.single_page, self.batch_page,
                      self.gallery_page, self.about_page]
        self.page_keys = ["single", "batch", "gallery", "about"]
        for page in self.pages:
            self.stack.addWidget(page)
        for key, page in zip(self.page_keys, self.pages):
            page.busy_changed.connect(
                lambda busy, k=key: self._on_page_busy(k, busy))
            page.message.connect(self.show_hint)

        self._build_status_bar()
        self.sidebar.select(0)
        self.stack.setCurrentIndex(0)
        if self.mock:
            self.show_hint("模型未就绪，已启用 Mock 演示数据", 12000)
        else:
            self.show_hint("模型已就绪，选择或拖入切片照片开始识别", 10000)

    # ---------------- 状态栏 ----------------
    def _build_status_bar(self):
        bar = QStatusBar()
        bar.setObjectName("appStatusBar")
        bar.setSizeGripEnabled(False)
        bar.setFixedHeight(30)
        self.setStatusBar(bar)

        self.state_label = QLabel()
        self.state_label.setContentsMargins(12, 0, 8, 0)
        bar.addWidget(self.state_label)
        self.hint_label = QLabel("")
        self.hint_label.setContentsMargins(0, 0, 0, 0)
        self.hint_label.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        bar.addWidget(self.hint_label, 1)
        self.device_label = QLabel("CPU · ONNX Runtime · 26 类")
        self.device_label.setContentsMargins(8, 0, 12, 0)
        self.device_label.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        bar.addPermanentWidget(self.device_label)
        self._set_base_state()

    def _set_base_state(self):
        if self.mock:
            self._set_state("模型未就绪", theme.WARN)
        else:
            self._set_state("就绪", theme.ACCENT)

    def _set_state(self, text, color):
        self.state_label.setText("●  " + text)
        self.state_label.setStyleSheet(
            "color:%s; font-size:11px; font-weight:bold; background:transparent;"
            % color)

    def _on_page_busy(self, key, busy):
        if busy:
            self._busy_pages.add(key)
        else:
            self._busy_pages.discard(key)
        if self._busy_pages:
            self._set_state("识别中", theme.SKY)
        else:
            self._set_base_state()

    def show_hint(self, text, timeout=7000):
        self._hint_token += 1
        token = self._hint_token
        self.hint_label.setText(text or "")
        self.hint_label.setToolTip(text or "")

        def clear():
            if token == self._hint_token:
                self.hint_label.setText("")
        QTimer.singleShot(timeout, clear)

    # ---------------- 导航 ----------------
    def switch_page(self, index):
        if not (0 <= index < len(self.pages)):
            return
        self.stack.setCurrentIndex(index)
        self.sidebar.select(index)
        hints = [
            "单张识别：拖入图像、Ctrl+V 粘贴或点击选择文件",
            "批量识别：添加图片或文件夹后点击「开始识别」",
            "类别图鉴：搜索、按系统筛选，点击卡片查看知识卡",
            "关于系统：模型架构、指标、数据集与免责声明",
        ]
        if index < len(hints):
            self.show_hint(hints[index], 5000)

    # ---------------- 生命周期 ----------------
    def closeEvent(self, event):
        for page in self.pages:
            try:
                page.shutdown()
            except Exception:
                pass
        super(MainWindow, self).closeEvent(event)


# ==========================================================================
# 入口
# ==========================================================================
def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    configure_qt()
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(VERSION)
    theme.apply_theme(app)

    recognizer, reason = create_recognizer()
    window = MainWindow(recognizer, reason)
    window.show()

    try:
        print("[gui] started, mock=%s, reason=%s, size=%dx%d" % (
            bool(getattr(recognizer, "is_mock", False)), reason or "-",
            window.width(), window.height()), flush=True)
    except Exception:
        pass

    smoke = "--smoke" in argv
    if smoke:
        QTimer.singleShot(1800, app.quit)
    code = app.exec_()
    return code


if __name__ == "__main__":
    sys.exit(main())
