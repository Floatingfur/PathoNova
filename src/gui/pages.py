# -*- coding: utf-8 -*-
"""四个功能页面：单张识别 / 批量识别 / 类别图鉴 / 关于系统。

界面完全使用 PyQt5 与 QPainter 实现，不依赖 matplotlib / pyqtgraph。
"""
import base64
import csv
import datetime
import html as html_lib
import io
import os
from string import Template

import numpy as np
from PIL import Image, ImageOps
from PyQt5.QtCore import (QBuffer, QIODevice, QPointF, QRectF, QSize, Qt, QTimer,
                          pyqtSignal)
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QImage, QKeySequence,
                         QLinearGradient, QPainter, QPainterPath, QPen, QPixmap)
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog,
                             QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QScrollArea, QShortcut, QSizePolicy,
                             QStackedWidget, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from gui import (MODEL_DISPLAY_NAME, PROJECT_ROOT, RAW_DIR, format_percent,
                 gallery_image_path, iter_image_files, load_classes, load_meta,
                 metric, theme, widgets)
from gui.worker import (BatchWorker, HeatmapWorker, PredictWorker,
                        ThumbnailWorker, open_pil)

_EMPTY, _BUSY, _RESULT, _ERROR = 0, 1, 2, 3


# ==========================================================================
# 通用小工具
# ==========================================================================
def fmt_ms(value):
    try:
        value = float(value)
    except Exception:
        return "--"
    if value >= 1000:
        return "%.2f s" % (value / 1000.0)
    return "%.0f ms" % value


def now_text():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def stamp_text():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def clear_layout(layout):
    if layout is None:
        return
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child = item.layout()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        elif child is not None:
            clear_layout(child)


def make_button(text, object_name=None, height=36, min_width=None, parent=None):
    button = QPushButton(text, parent)
    if object_name:
        button.setObjectName(object_name)
    button.setFixedHeight(height)
    button.setCursor(Qt.PointingHandCursor)
    if min_width:
        button.setMinimumWidth(min_width)
    return button


def read_image_file(path):
    """读取图片，返回 (QPixmap, (w,h), 报告缩略图 JPEG bytes)。"""
    with Image.open(path) as handle:
        im = ImageOps.exif_transpose(handle)
        width, height = im.size
        rgb = im.convert("RGB")
    if max(rgb.size) > 3200:
        rgb.thumbnail((3200, 3200), Image.LANCZOS)
    preview = rgb.copy()
    preview.thumbnail((2400, 2400), Image.LANCZOS)
    pbuf = io.BytesIO()
    preview.save(pbuf, "JPEG", quality=92)
    pixmap = QPixmap()
    pixmap.loadFromData(pbuf.getvalue())
    rep = rgb.copy()
    rep.thumbnail((1100, 1100), Image.LANCZOS)
    rbuf = io.BytesIO()
    rep.save(rbuf, "JPEG", quality=84)
    return pixmap, (width, height), rbuf.getvalue()


def read_clipboard_image(qimage):
    """QImage -> (QPixmap, (w,h), PDF/报告 JPEG, 源 PNG bytes)。"""
    width, height = qimage.width(), qimage.height()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    qimage.save(buf, "PNG")
    png = bytes(buf.data())
    buf.close()
    pixmap = QPixmap.fromImage(qimage)
    with Image.open(io.BytesIO(png)) as handle:
        rgb = handle.convert("RGB")
    rep = rgb.copy()
    rep.thumbnail((1100, 1100), Image.LANCZOS)
    rbuf = io.BytesIO()
    rep.save(rbuf, "JPEG", quality=84)
    return pixmap, (width, height), rbuf.getvalue(), png


def find_local_image(mime):
    if mime is None or not mime.hasUrls():
        return None
    for url in mime.urls():
        if url.isLocalFile():
            path = url.toLocalFile()
            if path.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):
                return path
    return None


def safe_filename(name):
    bad = '<>:"/\\|?*\n\r\t'
    return "".join("_" if ch in bad else ch for ch in name).strip() or "切片"


# ==========================================================================
# 页面基类 / 装饰控件
# ==========================================================================
class BasePage(QWidget):
    busy_changed = pyqtSignal(bool)
    message = pyqtSignal(str)

    def __init__(self, parent=None):
        super(BasePage, self).__init__(parent)
        self.setObjectName("pageRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._busy_flag = False

    def _emit_busy(self, busy):
        busy = bool(busy)
        if self._busy_flag != busy:
            self._busy_flag = busy
            self.busy_changed.emit(busy)


class GlyphBadge(QWidget):
    """空态 / 错误态圆形图标。"""

    def __init__(self, kind="scan", diameter=78, color=None, parent=None):
        super(GlyphBadge, self).__init__(parent)
        self.kind = kind
        self.color = QColor(color or theme.ACCENT)
        self.setFixedSize(diameter, diameter)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        bg = QColor(self.color)
        bg.setAlpha(16)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(rect)
        border = QColor(self.color)
        border.setAlpha(80)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(border, 1.0))
        p.drawEllipse(rect)
        size = self.width() * 0.44
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        if self.kind == "scan":
            widgets.draw_scan_glyph(p, center, size, self.color)
        elif self.kind == "alert":
            p.setPen(QPen(self.color, max(2.2, self.width() / 24.0),
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(center.x(), center.y() - size * 0.30),
                       QPointF(center.x(), center.y() + size * 0.10))
            p.setBrush(self.color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(center.x(), center.y() + size * 0.30),
                          max(2.0, self.width() / 30.0),
                          max(2.0, self.width() / 30.0))
        else:
            widgets.draw_scan_glyph(p, center, size, self.color)
        p.end()


# ==========================================================================
# 单张识别页
# ==========================================================================
class SinglePage(BasePage):
    def __init__(self, recognizer, parent=None):
        super(SinglePage, self).__init__(parent)
        self.recognizer = recognizer
        self.mock = bool(getattr(recognizer, "is_mock", False))
        self._source = None
        self._pixmap = QPixmap()
        self._dims = None
        self._report_jpeg = b""
        self._image_label = ""
        self._result = None
        self._worker = None
        self._heat_worker = None
        self._heat_dialog = None
        self._req_id = 0
        self._last_dir = RAW_DIR if os.path.isdir(RAW_DIR) else os.path.expanduser("~")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(14)

        header = widgets.PageHeader(
            "单张识别",
            "上传一张 H&E 染色切片照片，获取 Top-5 类别、置信度与镜下知识卡")
        self.model_chip = widgets.Tag(
            "Mock 演示" if self.mock else "模型已就绪",
            theme.WARN if self.mock else theme.ACCENT, 10)
        header.add_right(self.model_chip)
        header.add_right(widgets.Tag("TTA 已启用", theme.SKY, 10))
        root.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body, 1)
        body.addWidget(self._build_left(), 48)
        body.addWidget(self._build_right(), 52)

        shortcut = QShortcut(QKeySequence("Ctrl+V"), self)
        shortcut.activated.connect(self.paste_from_clipboard)
        self.setFocusPolicy(Qt.StrongFocus)

    # ---------------- 构建 ----------------
    def _build_left(self):
        card = widgets.Card(padding=18, spacing=12)
        self.left_card = card
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        title = QLabel("图像预览")
        title.setObjectName("cardTitle")
        hint = QLabel("支持拖拽 / 粘贴 / 点击选择")
        hint.setObjectName("muted")
        row.addWidget(title)
        row.addStretch(1)
        row.addWidget(hint)
        card.add_layout(row)

        self.drop_zone = widgets.ImageDropArea()
        self.drop_zone.fileDropped.connect(self._on_file_dropped)
        self.drop_zone.clicked.connect(self.choose_file)
        card.add(self.drop_zone, 1)

        meta1 = QHBoxLayout()
        meta1.setContentsMargins(2, 0, 2, 0)
        meta1.setSpacing(8)
        self.file_label = widgets.ElidedLabel("尚未选择图片")
        self.file_label.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.TEXT)
        self.dims_label = QLabel("--")
        self.dims_label.setStyleSheet(
            "color:%s; font-size:11px; font-family:'Consolas'; background:transparent;"
            % theme.FAINT)
        meta1.addWidget(self.file_label, 1)
        meta1.addWidget(self.dims_label)
        card.add_layout(meta1)

        meta2 = QHBoxLayout()
        meta2.setContentsMargins(2, 0, 2, 0)
        meta2.setSpacing(8)
        tip = QLabel("拖拽、Ctrl+V 或点击预览即可更换图片")
        tip.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        self.image_elapsed_label = QLabel("耗时 --")
        self.image_elapsed_label.setStyleSheet(
            "color:%s; font-size:10px; font-family:'Consolas'; background:transparent;"
            % theme.FAINT)
        meta2.addWidget(tip)
        meta2.addStretch(1)
        meta2.addWidget(self.image_elapsed_label)
        card.add_layout(meta2)
        return card

    def _build_right(self):
        card = widgets.Card(padding=18, spacing=10)
        self.right_card = card
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        title = QLabel("识别结果")
        title.setObjectName("cardTitle")
        self.tts_hint = QLabel("视觉 / 文字晚期融合")
        self.tts_hint.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        row.addWidget(title)
        row.addStretch(1)
        row.addWidget(self.tts_hint)
        card.add_layout(row)

        self.stack = QStackedWidget()
        self.stack.setObjectName("innerStack")
        self.stack.addWidget(self._build_result_empty())
        self.stack.addWidget(self._build_result_busy())
        self.stack.addWidget(self._build_result_content())
        self.stack.addWidget(self._build_result_error())
        card.add(self.stack, 1)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 2, 0, 0)
        actions.setSpacing(8)
        self.btn_report = make_button("导出报告", "primary", 38)
        self.btn_copy = make_button("复制结果", None, 38)
        self.btn_heat = make_button("生成热力图", "sky", 38)
        self.btn_report.setToolTip("导出包含图像、Top-5 表格与知识卡的 HTML 报告")
        self.btn_copy.setToolTip("把识别结果与知识卡复制到剪贴板")
        self.btn_heat.setToolTip("使用遮挡敏感度生成可解释热力图")
        for btn in (self.btn_report, self.btn_copy, self.btn_heat):
            btn.setEnabled(False)
        self.btn_report.clicked.connect(self.export_report)
        self.btn_copy.clicked.connect(self.copy_result)
        self.btn_heat.clicked.connect(self.generate_heatmap)
        actions.addWidget(self.btn_report, 1)
        actions.addWidget(self.btn_copy, 1)
        actions.addWidget(self.btn_heat, 1)
        card.add_layout(actions)

        self.footer_label = QLabel("等待识别 · TTA 已启用")
        self.footer_label.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        card.add(self.footer_label)
        self.stack.setCurrentIndex(_EMPTY)
        return card

    def _build_result_empty(self):
        page = QWidget()
        page.setObjectName("transparentPage")
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(10)
        v.addStretch(1)
        badge = GlyphBadge("scan", 84)
        v.addWidget(badge, 0, Qt.AlignHCenter)
        title = QLabel("等待识别")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "color:%s; font-size:18px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        v.addWidget(title)
        hint = QLabel("在左侧上传一张 H&E 切片照片\n即可获得 Top-5 类别、置信度与镜下知识卡")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.MUTED)
        v.addWidget(hint)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        chips.addStretch(1)
        for text, color in (("自动识别 Top-5", theme.SKY),
                            ("类别知识卡", theme.ACCENT),
                            ("可解释热力图", theme.WARN)):
            chips.addWidget(widgets.Tag(text, color, 10))
        chips.addStretch(1)
        v.addLayout(chips)
        v.addStretch(1)
        return page

    def _build_result_busy(self):
        page = QWidget()
        page.setObjectName("transparentPage")
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(10)
        v.addStretch(1)
        self.spinner = widgets.Spinner(46)
        v.addWidget(self.spinner, 0, Qt.AlignHCenter)
        title = QLabel("识别中…")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "color:%s; font-size:18px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        v.addWidget(title)
        hint = QLabel("正在提取视觉特征并进行视觉 / 文字晚期融合")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(
            "color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        v.addWidget(hint)
        bar = QWidget()
        bar.setFixedWidth(230)
        bv = QVBoxLayout(bar)
        bv.setContentsMargins(0, 6, 0, 0)
        qbar = self._make_busy_bar()
        bv.addWidget(qbar)
        v.addWidget(bar, 0, Qt.AlignHCenter)
        v.addStretch(1)
        return page

    @staticmethod
    def _make_busy_bar():
        from PyQt5.QtWidgets import QProgressBar
        qbar = QProgressBar()
        qbar.setRange(0, 0)
        qbar.setTextVisible(False)
        qbar.setFixedHeight(6)
        return qbar

    def _build_result_error(self):
        page = QWidget()
        page.setObjectName("transparentPage")
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(10)
        v.addStretch(1)
        v.addWidget(GlyphBadge("alert", 76, theme.DANGER), 0, Qt.AlignHCenter)
        title = QLabel("识别失败")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "color:%s; font-size:17px; font-weight:bold; background:transparent;"
            % theme.DANGER)
        v.addWidget(title)
        self.error_label = QLabel("请重试或更换图片。")
        self.error_label.setAlignment(Qt.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.MUTED)
        v.addWidget(self.error_label)
        retry = make_button("重新识别", None, 34, 120)
        retry.clicked.connect(self._start_inference)
        v.addWidget(retry, 0, Qt.AlignHCenter)
        v.addStretch(1)
        return page

    def _build_result_content(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("transparentPage")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 2, 4, 2)
        v.setSpacing(10)

        summary = QHBoxLayout()
        summary.setContentsMargins(0, 0, 0, 0)
        summary.setSpacing(8)
        left = QVBoxLayout()
        left.setSpacing(5)
        self.name_label = QLabel("--")
        self.name_label.setWordWrap(True)
        self.name_label.setStyleSheet(
            "color:%s; font-size:28px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(8)
        self.system_tag = widgets.Tag("--", theme.ACCENT, 11)
        self.class_id_label = widgets.ElidedLabel("--")
        self.class_id_label.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        meta.addWidget(self.system_tag)
        meta.addWidget(self.class_id_label, 1)
        meta.addStretch(1)
        left.addWidget(self.name_label)
        left.addLayout(meta)
        right = QVBoxLayout()
        right.setSpacing(0)
        self.conf_label = QLabel("--")
        self.conf_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.conf_label.setStyleSheet(
            "color:%s; font-size:34px; font-weight:bold; background:transparent;"
            % theme.MUTED)
        conf_caption = QLabel("置信度")
        conf_caption.setAlignment(Qt.AlignRight)
        conf_caption.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        right.addWidget(self.conf_label)
        right.addWidget(conf_caption)
        summary.addLayout(left, 1)
        summary.addLayout(right)
        v.addLayout(summary)

        self.warning_box = QFrame()
        self.warning_box.setObjectName("warnBox")
        wb = QHBoxLayout(self.warning_box)
        wb.setContentsMargins(12, 8, 12, 8)
        warn_label = QLabel("置信度较低，建议结合镜下结构人工复核")
        warn_label.setWordWrap(True)
        warn_label.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.WARN)
        wb.addWidget(warn_label)
        self.warning_box.hide()
        v.addWidget(self.warning_box)

        top5_head = QHBoxLayout()
        top5_head.setContentsMargins(0, 2, 0, 0)
        top5_head.setSpacing(8)
        top5_title = QLabel("Top-5 概率")
        top5_title.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold; background:transparent;"
            % theme.TEXT)
        top5_hint = QLabel("视觉 / 文字晚期融合输出")
        top5_hint.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        top5_head.addWidget(top5_title)
        top5_head.addStretch(1)
        top5_head.addWidget(top5_hint)
        v.addLayout(top5_head)

        self.prob_rows = []
        for i in range(5):
            row = widgets.ProbRow(i + 1)
            self.prob_rows.append(row)
            v.addWidget(row)

        v.addWidget(widgets.hline())

        knowledge = QFrame()
        knowledge.setObjectName("knowledgeCard")
        self.knowledge_frame = knowledge
        kv = QVBoxLayout(knowledge)
        kv.setContentsMargins(14, 12, 14, 12)
        kv.setSpacing(7)
        khead = QHBoxLayout()
        ktitle = QLabel("类别知识卡")
        ktitle.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold; background:transparent;"
            % theme.TEXT)
        ksrc = QLabel("病理教学知识卡")
        ksrc.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        khead.addWidget(ktitle)
        khead.addStretch(1)
        khead.addWidget(ksrc)
        kv.addLayout(khead)

        kv.addWidget(widgets.section_label("定义"))
        self.definition_label = widgets.wrapped_label("--", 12, theme.TEXT)
        kv.addWidget(self.definition_label)

        kv.addWidget(widgets.section_label("镜下特征"))
        self.micro_box = QVBoxLayout()
        self.micro_box.setContentsMargins(0, 0, 0, 0)
        self.micro_box.setSpacing(3)
        kv.addLayout(self.micro_box)

        kv.addWidget(widgets.section_label("鉴别诊断"))
        self.diff_box = QVBoxLayout()
        self.diff_box.setContentsMargins(0, 0, 0, 0)
        self.diff_box.setSpacing(3)
        kv.addLayout(self.diff_box)

        slide_row = QHBoxLayout()
        slide_row.setContentsMargins(0, 2, 0, 0)
        slide_row.setSpacing(8)
        slide_title = widgets.section_label("标本编号")
        slide_title.setFixedWidth(56)
        self.slide_box = QHBoxLayout()
        self.slide_box.setContentsMargins(0, 0, 0, 0)
        self.slide_box.setSpacing(6)
        slide_row.addWidget(slide_title)
        slide_row.addLayout(self.slide_box)
        slide_row.addStretch(1)
        kv.addLayout(slide_row)
        v.addWidget(knowledge)
        v.addStretch(1)

        scroll.setWidget(content)
        self.result_scroll = scroll
        return scroll

    # ---------------- 状态 ----------------
    def _set_ui_busy(self, busy, title="识别中…", hint="正在提取视觉与文本特征"):
        self._emit_busy(busy)
        self.spinner.start() if busy else self.spinner.stop()
        self.drop_zone.set_busy(busy, title, hint)
        for btn in (self.btn_report, self.btn_copy, self.btn_heat):
            if busy:
                btn.setEnabled(False)
        if busy:
            self.stack.setCurrentIndex(_BUSY)

    def _load_done(self):
        self.btn_report.setEnabled(True)
        self.btn_copy.setEnabled(True)
        self.btn_heat.setEnabled(True)

    # ---------------- 图片输入 ----------------
    def choose_file(self):
        if self._busy_flag:
            self.message.emit("正在识别中，请稍候…")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "选择病理切片照片", self._last_dir,
            "图片文件 (*.jpg *.jpeg *.png *.bmp *.webp)")
        if path:
            self.load_file(path)

    def load_file(self, path):
        """载入文件并自动触发识别（截图脚本也复用此入口）。"""
        if self._busy_flag:
            self.message.emit("正在识别中，请稍候…")
            return
        try:
            pixmap, dims, report = read_image_file(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "无法打开图片", "文件读取失败：\n%s" % exc)
            return
        self._last_dir = os.path.dirname(os.path.abspath(path))
        self._accept_image(("path", path), os.path.basename(path),
                           pixmap, dims, report, tooltip=path)

    def _on_file_dropped(self, path):
        self.load_file(path)

    def paste_from_clipboard(self):
        if not self.isVisible():
            return
        if self._busy_flag:
            self.message.emit("正在识别中，请稍候…")
            return
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        path = find_local_image(mime)
        if path:
            self.load_file(path)
            return
        if mime is not None and mime.hasImage():
            qimage = clipboard.image()
            if qimage.isNull():
                self.message.emit("剪贴板中没有可用的图片")
                return
            try:
                pixmap, dims, report, png = read_clipboard_image(qimage)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "无法粘贴图片", str(exc))
                return
            self._last_dir = os.path.expanduser("~")
            self._accept_image(("bytes", png), "剪贴板图像", pixmap, dims, report,
                               tooltip="剪贴板图像")
            return
        self.message.emit("剪贴板中没有图片，请复制图片或文件后再试")

    def _accept_image(self, source, label, pixmap, dims, report_jpeg, tooltip=""):
        self._source = source
        self._pixmap = pixmap
        self._dims = dims
        self._report_jpeg = report_jpeg
        self._image_label = label
        self._result = None
        self.drop_zone.set_pixmap(pixmap)
        self.file_label.setText(label)
        self.file_label.setToolTip(tooltip or label)
        self.dims_label.setText("%d × %d px" % dims)
        self.image_elapsed_label.setText("耗时 --")
        self.warning_box.hide()
        self.stack.setCurrentIndex(_BUSY)
        self._start_inference()

    # ---------------- 推理 ----------------
    def _start_inference(self):
        if not self._source:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._req_id += 1
        req_id = self._req_id
        for btn in (self.btn_report, self.btn_copy, self.btn_heat):
            btn.setEnabled(False)
        self.stack.setCurrentIndex(_BUSY)
        self._set_ui_busy(True)
        self.footer_label.setText("识别中… · TTA 已启用")
        worker = PredictWorker(self.recognizer, self._source, req_id, True, self)
        worker.result.connect(self._on_result)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        self.message.emit("正在识别「%s」…" % self._image_label)
        worker.start()

    def _on_worker_finished(self):
        worker = self.sender()
        if worker is not None:
            worker.deleteLater()
        if self._worker is worker:
            self._worker = None

    def _on_result(self, req_id, result):
        if req_id != self._req_id:
            return
        self._result = result
        self._render_result(result)
        self._set_ui_busy(False)
        self.stack.setCurrentIndex(_RESULT)
        self._load_done()
        self.message.emit("识别完成：%s" % result["top"][0]["name"])

    def _on_failed(self, req_id, error):
        if req_id != self._req_id:
            return
        self._set_ui_busy(False)
        self.error_label.setText(error or "未知错误")
        self.stack.setCurrentIndex(_ERROR)
        self.footer_label.setText("识别失败 · TTA 已启用")
        self.message.emit("识别失败：%s" % error)

    def _render_result(self, result):
        top = result.get("top") or []
        if not top:
            self.error_label.setText("模型没有返回任何类别。")
            self.stack.setCurrentIndex(_ERROR)
            return
        best = top[0]
        self.name_label.setText(best.get("name") or "未知类别")
        self.system_tag.set_tag(best.get("system") or "未分类",
                                theme.system_color(best.get("system")), 11)
        self.class_id_label.setText("类别 ID · %s" % (best.get("class_id") or "--"))
        prob = float(best.get("prob", 0.0))
        self.conf_label.setText("%.1f%%" % (prob * 100.0))
        self.conf_label.setStyleSheet(
            "color:%s; font-size:34px; font-weight:bold; background:transparent;"
            % theme.prob_color(prob))
        self.warning_box.setVisible(prob < 0.45)

        for i, row in enumerate(self.prob_rows):
            if i < len(top):
                item = top[i]
                row.show()
                row.set_data(item.get("name", "--"), item.get("prob", 0.0), i == 0)
            else:
                row.hide()

        self.definition_label.setText(best.get("definition") or "暂无定义。")
        clear_layout(self.micro_box)
        micro = list(best.get("microscopy") or [])
        for text in micro[:4]:
            self.micro_box.addWidget(widgets.bullet_label(text))
        if len(micro) > 4:
            more = QLabel("另有 %d 条镜下特征，可在「类别图鉴」查看完整知识卡"
                          % (len(micro) - 4))
            more.setStyleSheet(
                "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
            self.micro_box.addWidget(more)
        if not micro:
            self.micro_box.addWidget(widgets.wrapped_label("暂无记录。", 12, theme.MUTED))

        clear_layout(self.diff_box)
        diff = list(best.get("differential") or [])
        for text in diff[:2]:
            self.diff_box.addWidget(widgets.bullet_label(text))
        if not diff:
            self.diff_box.addWidget(widgets.wrapped_label("暂无记录。", 12, theme.MUTED))

        clear_layout(self.slide_box)
        slides = list(best.get("slide_no") or [])
        if slides:
            for number in slides:
                self.slide_box.addWidget(
                    widgets.Tag("切片 %s" % number, theme.SKY, 10))
        else:
            self.slide_box.addWidget(widgets.wrapped_label("—", 12, theme.MUTED))

        elapsed = result.get("elapsed_ms", 0.0)
        note = "Mock 演示数据" if (self.mock or result.get("mock")) else "SliceCLIP ONNX 模型"
        self.footer_label.setText("推理耗时 %s · TTA 已启用 · %s" % (fmt_ms(elapsed), note))
        self.image_elapsed_label.setText("耗时 %s" % fmt_ms(elapsed))
        self.result_scroll.verticalScrollBar().setValue(0)

    # ---------------- 结果操作 ----------------
    def _result_text(self):
        if not self._result:
            return ""
        top = self._result.get("top") or []
        best = top[0]
        lines = [
            "病理切片智能识别结果",
            "图片：%s" % self._image_label,
            "尺寸：%d × %d px" % self._dims if self._dims else "",
            "预测类别：%s（%s）" % (best.get("name", "--"), best.get("system", "--")),
            "置信度：%.1f%%" % (float(best.get("prob", 0.0)) * 100.0),
            "",
            "Top-5：",
        ]
        for i, item in enumerate(top):
            lines.append("  %d. %s  %.1f%%" % (i + 1, item.get("name", "--"),
                                               float(item.get("prob", 0.0)) * 100.0))
        lines += [
            "",
            "定义：%s" % (best.get("definition") or "--"),
            "镜下特征：",
        ]
        for text in (best.get("microscopy") or []):
            lines.append("  - %s" % text)
        lines += ["鉴别诊断："]
        for text in (best.get("differential") or []):
            lines.append("  - %s" % text)
        slide_no = best.get("slide_no") or []
        lines.append("标本编号：%s" % ("、".join(str(s) for s in slide_no) or "--"))
        if self.mock:
            lines += ["", "注：当前为 Mock 演示数据（模型尚未就绪）。"]
        return "\n".join(lines)

    def copy_result(self):
        if not self._result:
            return
        QApplication.clipboard().setText(self._result_text())
        self.btn_copy.setText("已复制")
        QTimer.singleShot(1400, lambda: self.btn_copy.setText("复制结果"))
        self.message.emit("识别结果已复制到剪贴板")

    def export_report(self):
        if not self._result:
            return
        default_dir = os.path.join(PROJECT_ROOT, "work")
        if not os.path.isdir(default_dir):
            default_dir = os.path.expanduser("~")
        best = self._result["top"][0]
        default_name = "切片识别报告_%s_%s.html" % (
            safe_filename(best.get("name", "类别")), stamp_text())
        path, _ = QFileDialog.getSaveFileName(
            self, "导出识别报告", os.path.join(default_dir, default_name),
            "HTML 报告 (*.html)")
        if not path:
            return
        if not path.lower().endswith(".html"):
            path += ".html"
        try:
            content = build_report_html(self._result, self._image_label, self._dims,
                                        self._report_jpeg, self.mock)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", "无法写入报告：\n%s" % exc)
            return
        self.message.emit("报告已导出：%s" % path)

    def generate_heatmap(self):
        if not self._result or not self._source:
            return
        if self._heat_worker is not None and self._heat_worker.isRunning():
            return
        self.btn_heat.setEnabled(False)
        self.btn_heat.setText("生成中…")
        self.drop_zone.set_busy(True, "生成热力图…", "正在逐块遮挡图像，计算模型关注区域")
        self._emit_busy(True)
        self.message.emit("正在生成遮挡敏感度热力图…")
        worker = HeatmapWorker(self.recognizer, self._source,
                               self._result["top"][0].get("index"), self)
        worker.result.connect(self._on_heatmap)
        worker.failed.connect(self._on_heatmap_failed)
        worker.finished.connect(self._on_heat_worker_finished)
        self._heat_worker = worker
        worker.start()

    def _restore_heat_button(self):
        self.btn_heat.setText("生成热力图")
        self.btn_heat.setEnabled(True)
        self.drop_zone.set_busy(False)
        self._emit_busy(False)

    def _on_heatmap(self, heat):
        self._restore_heat_button()
        if not self._result:
            return
        best = self._result["top"][0]
        dialog = HeatmapDialog(self._pixmap, heat, best.get("name", "--"),
                               self._image_label, theme.system_color(best.get("system")),
                               self)
        self._heat_dialog = dialog
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        dialog.destroyed.connect(lambda *_: self._forget_heat_dialog(dialog))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        self.message.emit("热力图已生成：%s" % best.get("name", "--"))

    def _on_heatmap_failed(self, error):
        self._restore_heat_button()
        QMessageBox.warning(self, "热力图生成失败", error)
        self.message.emit("热力图生成失败")

    def _on_heat_worker_finished(self):
        worker = self.sender()
        if worker is not None:
            worker.deleteLater()
        if self._heat_worker is worker:
            self._heat_worker = None

    def _forget_heat_dialog(self, dialog):
        if self._heat_dialog is dialog:
            self._heat_dialog = None

    def shutdown(self):
        for worker in (self._worker, self._heat_worker):
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                if not worker.wait(3000):
                    worker.terminate()
                    worker.wait(1000)
        if self._heat_dialog is not None:
            try:
                self._heat_dialog.close()
            except Exception:
                self._heat_dialog = None


# ==========================================================================
# 批量识别页
# ==========================================================================
class BatchPage(BasePage):
    def __init__(self, recognizer, parent=None):
        super(BatchPage, self).__init__(parent)
        self.recognizer = recognizer
        self.mock = bool(getattr(recognizer, "is_mock", False))
        self._paths = []
        self._row_results = {}
        self._worker = None
        self._last_dir = RAW_DIR if os.path.isdir(RAW_DIR) else os.path.expanduser("~")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(14)
        header = widgets.PageHeader(
            "批量识别",
            "一次导入多张切片照片，自动识别并导出结构化结果")
        header.add_right(widgets.Tag("支持 JPG / PNG", theme.SKY, 10))
        header.add_right(widgets.Tag("Mock 演示" if self.mock else "模型已就绪",
                                     theme.WARN if self.mock else theme.ACCENT, 10))
        root.addWidget(header)

        root.addWidget(self._build_toolbar())
        root.addWidget(self._build_table_card(), 1)

    # ---------------- 构建 ----------------
    def _build_toolbar(self):
        card = widgets.Card(padding=12, spacing=0)
        card.setFixedHeight(66)
        row = QHBoxLayout()
        row.setContentsMargins(2, 0, 2, 0)
        row.setSpacing(8)
        self.btn_add_files = make_button("添加文件", None, 36)
        self.btn_add_folder = make_button("添加文件夹", None, 36)
        self.btn_start = make_button("开始识别", "primary", 36, 130)
        self.btn_export = make_button("导出 CSV", None, 36)
        self.btn_clear = make_button("清空", "danger", 36, 74)
        self.btn_add_files.clicked.connect(self._add_files)
        self.btn_add_folder.clicked.connect(self._add_folder)
        self.btn_start.clicked.connect(self.start_batch)
        self.btn_export.clicked.connect(self.export_csv)
        self.btn_clear.clicked.connect(self.clear_all)
        self.btn_export.setEnabled(False)
        hint = QLabel("支持 JPG / PNG · 添加文件夹时自动递归子目录")
        hint.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        row.addWidget(self.btn_add_files)
        row.addWidget(self.btn_add_folder)
        row.addSpacing(4)
        row.addWidget(hint)
        row.addStretch(1)
        row.addWidget(self.btn_start)
        row.addWidget(self.btn_export)
        row.addWidget(self.btn_clear)
        card.add_layout(row)
        return card

    def _build_table_card(self):
        card = widgets.Card(padding=14, spacing=10)
        head = QHBoxLayout()
        head.setContentsMargins(2, 0, 2, 0)
        head.setSpacing(8)
        title = QLabel("文件列表")
        title.setObjectName("cardTitle")
        self.count_label = QLabel("共 0 张")
        self.count_label.setStyleSheet(
            "color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        self.table_hint = QLabel("识别结果可一键导出为 CSV（UTF-8 BOM，Excel 中文不乱码）")
        self.table_hint.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        head.addWidget(title)
        head.addWidget(self.count_label)
        head.addStretch(1)
        head.addWidget(self.table_hint)
        card.add_layout(head)

        self.stack = QStackedWidget()
        self.stack.setObjectName("innerStack")
        self.stack.addWidget(self._build_empty())
        self.stack.addWidget(self._build_table())
        card.add(self.stack, 1)

        progress_row = QHBoxLayout()
        progress_row.setContentsMargins(2, 2, 2, 0)
        progress_row.setSpacing(10)
        from PyQt5.QtWidgets import QProgressBar
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress_label = QLabel("已完成 0/0")
        self.progress_label.setStyleSheet(
            "color:%s; font-size:11px; font-family:'Consolas'; background:transparent;"
            % theme.MUTED)
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.progress_label)
        card.add_layout(progress_row)

        stats = QHBoxLayout()
        stats.setContentsMargins(0, 0, 0, 0)
        stats.setSpacing(8)
        self.stat_total = widgets.MiniStat("总数", "0", theme.TEXT)
        self.stat_avg = widgets.MiniStat("平均置信度", "--", theme.ACCENT)
        self.stat_low = widgets.MiniStat("低置信度 <0.5", "0", theme.DANGER)
        self.stat_high = widgets.MiniStat("高置信度 ≥0.8", "0", theme.ACCENT)
        for stat in (self.stat_total, self.stat_avg, self.stat_low, self.stat_high):
            stats.addWidget(stat, 1)
        card.add_layout(stats)
        return card

    def _build_empty(self):
        page = QWidget()
        page.setObjectName("transparentPage")
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        v.addStretch(1)
        v.addWidget(GlyphBadge("scan", 78), 0, Qt.AlignHCenter)
        title = QLabel("尚未添加图片")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "color:%s; font-size:16px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        hint = QLabel("点击「添加文件」或「添加文件夹」，批量拖入 H&E 切片照片")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        add_btn = make_button("添加图片", "primary", 34, 120)
        add_btn.clicked.connect(self._add_files)
        v.addWidget(title)
        v.addWidget(hint)
        v.addWidget(add_btn, 0, Qt.AlignHCenter)
        v.addStretch(1)
        return page

    def _build_table(self):
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["序号", "文件名", "预测类别", "置信度", "次优类别", "耗时", "状态"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        header = self.table.horizontalHeader()
        header.setFixedHeight(38)
        header.setHighlightSections(False)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        for col, width in ((2, 158), (3, 88), (4, 148), (5, 82), (6, 88)):
            header.setSectionResizeMode(col, QHeaderView.Fixed)
            self.table.setColumnWidth(col, width)
        self.table.setColumnWidth(0, 54)
        return self.table

    # ---------------- 文件管理 ----------------
    def _add_files(self):
        if self._busy_flag:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "添加切片照片", self._last_dir,
            "图片文件 (*.jpg *.jpeg *.png *.bmp *.webp)")
        if paths:
            self._last_dir = os.path.dirname(os.path.abspath(paths[0]))
            self.add_paths(paths)
            self.message.emit("已添加 %d 张图片" % len(paths))

    def _add_folder(self):
        if self._busy_flag:
            return
        folder = QFileDialog.getExistingDirectory(self, "选择图片文件夹", self._last_dir)
        if not folder:
            return
        self._last_dir = folder
        paths = iter_image_files(folder)
        added = self.add_paths(paths)
        self.message.emit("从文件夹添加了 %d 张图片" % added)

    def add_paths(self, paths):
        """添加图片路径；返回实际新增数量（截图脚本可复用）。"""
        added = 0
        existing = set(self._paths)
        for path in paths:
            try:
                path = os.path.abspath(path)
            except Exception:
                continue
            if path in existing or not os.path.isfile(path):
                continue
            existing.add(path)
            self._paths.append(path)
            self._append_row(path)
            added += 1
        if added:
            self.stack.setCurrentIndex(1)
            self.count_label.setText("共 %d 张" % len(self._paths))
            self.btn_export.setEnabled(any(self._row_results.values()))
            if not self._row_results:
                self.progress.setRange(0, len(self._paths))
                self.progress.setValue(0)
                self.progress_label.setText("已完成 0/%d" % len(self._paths))
        self.stat_total.set_value(str(len(self._paths)), theme.TEXT)
        return added

    def _append_row(self, path):
        table = self.table
        row = table.rowCount()
        table.insertRow(row)
        seq = self._cell("%02d" % (row + 1), theme.FAINT,
                         Qt.AlignCenter | Qt.AlignVCenter)
        name = self._cell(os.path.basename(path), theme.TEXT,
                          Qt.AlignLeft | Qt.AlignVCenter)
        name.setToolTip(path)
        table.setItem(row, 0, seq)
        table.setItem(row, 1, name)
        for col in (2, 3, 4, 5):
            table.setItem(row, col, self._cell("—", theme.FAINT,
                                               Qt.AlignCenter | Qt.AlignVCenter))
        table.setItem(row, 6, self._cell("待识别", theme.MUTED,
                                         Qt.AlignCenter | Qt.AlignVCenter))

    @staticmethod
    def _cell(text, color=None, align=None, bold=False, bg=None):
        item = QTableWidgetItem(str(text))
        item.setTextAlignment(align if align is not None
                              else (Qt.AlignLeft | Qt.AlignVCenter))
        if color:
            item.setForeground(QColor(color))
        if bg is not None:
            item.setBackground(bg)
        if bold:
            item.setFont(theme.make_font(12, bold=True))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        return item

    def _set_status(self, row, text, color):
        item = self.table.item(row, 6)
        if item is None:
            return
        item.setText(text)
        item.setForeground(QColor(color))
        item.setFont(theme.make_font(12, bold=(text in ("完成", "失败"))))

    def clear_all(self):
        if self._busy_flag:
            return
        if self._paths and QMessageBox.question(
                self, "清空列表", "确定清空当前所有图片与识别结果吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._paths = []
        self._row_results = {}
        self.table.setRowCount(0)
        self.stack.setCurrentIndex(0)
        self.count_label.setText("共 0 张")
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress_label.setText("已完成 0/0")
        self.btn_export.setEnabled(False)
        self.stat_total.set_value("0", theme.TEXT)
        self.stat_avg.set_value("--", theme.ACCENT)
        self.stat_low.set_value("0", theme.DANGER)
        self.stat_high.set_value("0", theme.ACCENT)
        self.message.emit("列表已清空")

    # ---------------- 批量推理 ----------------
    def start_batch(self):
        if self._busy_flag:
            return
        if not self._paths:
            QMessageBox.information(self, "没有图片", "请先添加需要识别的切片照片。")
            return
        self._row_results = {}
        for row in range(self.table.rowCount()):
            for col in (2, 3, 4, 5):
                self.table.item(row, col).setText("—")
                self.table.item(row, col).setForeground(QColor(theme.FAINT))
                self.table.item(row, col).setBackground(QColor(0, 0, 0, 0))
            self._set_status(row, "排队中", theme.MUTED)
        self._set_status(0, "识别中", theme.SKY)
        self.progress.setRange(0, len(self._paths))
        self.progress.setValue(0)
        self.progress_label.setText("已完成 0/%d" % len(self._paths))
        self.stat_avg.set_value("--", theme.ACCENT)
        self.stat_low.set_value("0", theme.DANGER)
        self.stat_high.set_value("0", theme.ACCENT)
        self._set_busy_ui(True)
        self.message.emit("开始批量识别：共 %d 张" % len(self._paths))

        worker = BatchWorker(self.recognizer, self._paths, topk=3, parent=self)
        worker.item_done.connect(self._on_item)
        worker.progress.connect(self._on_progress)
        worker.all_done.connect(self._on_all_done)
        worker.failed.connect(self._on_batch_failed)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        worker.start()

    def _set_busy_ui(self, busy):
        self._emit_busy(busy)
        self.btn_add_files.setEnabled(not busy)
        self.btn_add_folder.setEnabled(not busy)
        self.btn_clear.setEnabled(not busy)
        self.btn_start.setEnabled(not busy)
        self.btn_start.setText("识别中…" if busy else "开始识别")
        if busy:
            self.btn_export.setEnabled(False)

    def is_running(self):
        return bool(self._worker is not None and self._worker.isRunning())

    def _on_item(self, index, result):
        if index < 0 or index >= self.table.rowCount():
            return
        self._row_results[index] = result
        row = index
        if result.get("ok"):
            top = result.get("top") or []
            if top:
                best = top[0]
                prob = float(best.get("prob", 0.0))
                color = theme.prob_color(prob)
                self.table.item(row, 2).setText(best.get("name", "--"))
                self.table.item(row, 2).setForeground(QColor(theme.TEXT))
                self.table.item(row, 2).setToolTip(
                    "%s（%s）" % (best.get("name", ""), best.get("system", "")))
                conf = self.table.item(row, 3)
                conf.setText("%.1f%%" % (prob * 100.0))
                conf.setForeground(QColor(color))
                conf.setFont(theme.make_font(12, bold=True))
                conf.setToolTip("%s：%.1f%%" % (best.get("name", ""), prob * 100.0))
                tint = QColor(color)
                tint.setAlpha(26)
                conf.setBackground(tint)
                second = top[1].get("name", "—") if len(top) > 1 else "—"
                self.table.item(row, 4).setText(second)
                self.table.item(row, 4).setForeground(QColor(theme.MUTED))
                self.table.item(row, 4).setToolTip(second)
                self.table.item(row, 5).setText(fmt_ms(result.get("elapsed_ms")))
                self.table.item(row, 5).setForeground(QColor(theme.FAINT))
                self._set_status(row, "完成", theme.ACCENT)
            else:
                self._set_status(row, "无结果", theme.WARN)
        else:
            for col in (2, 3, 4, 5):
                self.table.item(row, col).setText("—")
            self.table.item(row, 1).setToolTip(
                "%s\n错误：%s" % (result.get("path", ""), result.get("error", "")))
            self._set_status(row, "失败", theme.DANGER)
        if row + 1 < self.table.rowCount() and (row + 1) not in self._row_results:
            self._set_status(row + 1, "识别中", theme.SKY)
        self._update_stats()

    def _on_progress(self, done, total):
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        self.progress_label.setText("已完成 %d/%d" % (done, total))

    def _update_stats(self):
        results = [self._row_results[i] for i in sorted(self._row_results)]
        valid = [float(r["top"][0]["prob"]) for r in results
                 if r.get("ok") and r.get("top")]
        self.stat_total.set_value(str(len(self._paths)), theme.TEXT)
        if valid:
            avg = sum(valid) / len(valid)
            self.stat_avg.set_value("%.1f%%" % (avg * 100.0), theme.prob_color(avg))
            low = sum(1 for p in valid if p < 0.5)
            high = sum(1 for p in valid if p >= 0.8)
            self.stat_low.set_value(str(low), theme.DANGER if low else theme.MUTED)
            self.stat_high.set_value(str(high), theme.ACCENT if high else theme.MUTED)
        else:
            self.stat_avg.set_value("--", theme.ACCENT)
            self.stat_low.set_value("0", theme.DANGER)
            self.stat_high.set_value("0", theme.ACCENT)
        failed = sum(1 for r in results if not r.get("ok"))
        if failed:
            self.table_hint.setText("识别完成：%d 张成功，%d 张失败" %
                                    (len(results) - failed, failed))
        elif results:
            self.table_hint.setText("识别完成：%d 张；可导出 CSV 或继续添加图片" %
                                    len(results))

    def _on_all_done(self, results):
        self._set_busy_ui(False)
        for row in range(self.table.rowCount()):
            if row not in self._row_results:
                self._set_status(row, "未处理", theme.MUTED)
        self.btn_export.setEnabled(bool(self._row_results))
        self.progress_label.setText("已完成 %d/%d" %
                                    (len(self._row_results), len(self._paths)))
        self.progress.setValue(len(self._row_results))
        self._update_stats()
        if self._row_results:
            results = [r for r in self._row_results.values() if r.get("ok")]
            if results:
                avg = sum(float(r["top"][0]["prob"]) for r in results if r.get("top")) / max(1, len(results))
                self.message.emit("批量识别完成：%d 张，平均置信度 %.1f%%" %
                                  (len(results), avg * 100.0))
        self._emit_busy(False)

    def _on_batch_failed(self, error):
        self.message.emit("批量识别出错：%s" % error)

    def _on_worker_finished(self):
        worker = self.sender()
        if worker is not None:
            worker.deleteLater()
        if self._worker is worker:
            self._worker = None

    # ---------------- 导出 ----------------
    def export_csv(self):
        results = [self._row_results[i] for i in sorted(self._row_results)]
        if not results:
            QMessageBox.information(self, "没有结果", "请先完成批量识别后再导出。")
            return
        default_dir = os.path.join(PROJECT_ROOT, "work")
        if not os.path.isdir(default_dir):
            default_dir = os.path.expanduser("~")
        default_path = os.path.join(default_dir,
                                    "批量识别结果_%s.csv" % stamp_text())
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 CSV", default_path, "CSV 文件 (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["序号", "文件名", "完整路径", "预测类别", "系统",
                                 "置信度", "次优类别", "耗时(ms)", "状态", "错误信息"])
                for i, res in enumerate(results):
                    name = os.path.basename(res.get("path", ""))
                    if res.get("ok") and res.get("top"):
                        top = res["top"]
                        best = top[0]
                        second = top[1].get("name", "") if len(top) > 1 else ""
                        writer.writerow([i + 1, name, res.get("path", ""),
                                         best.get("name", ""), best.get("system", ""),
                                         "%.4f" % float(best.get("prob", 0.0)),
                                         second, "%.1f" % float(res.get("elapsed_ms", 0.0)),
                                         "成功", ""])
                    else:
                        writer.writerow([i + 1, name, res.get("path", ""), "", "", "",
                                         "", "", "失败", res.get("error", "")])
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", "无法写入 CSV：\n%s" % exc)
            return
        self.message.emit("CSV 已导出：%s" % path)

    def shutdown(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.requestInterruption()
            if not self._worker.wait(3000):
                self._worker.terminate()
                self._worker.wait(1000)


# ==========================================================================
# 类别图鉴页
# ==========================================================================
class GalleryPage(BasePage):
    def __init__(self, recognizer, parent=None):
        super(GalleryPage, self).__init__(parent)
        self.recognizer = recognizer
        self.classes = load_classes()
        self._cards = {}
        self._thumbs = {}
        self._visible = []
        self._cols = 4
        self._thumb_worker = None
        self._thumbs_started = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(14)
        header = widgets.PageHeader(
            "类别图鉴",
            "26 个病变类别 · 11 个系统 · 点击卡片查看完整知识卡")
        self.count_tag = widgets.Tag("共 %d 个类别" % len(self.classes),
                                     theme.ACCENT, 10)
        header.add_right(self.count_tag)
        root.addWidget(header)

        root.addWidget(self._build_filters())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("transparentPage")
        self.grid = QGridLayout(self.container)
        self.grid.setContentsMargins(0, 2, 10, 8)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(14)
        self.grid.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

        self.empty_label = QLabel("没有匹配的类别，请调整关键词或系统筛选。")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setStyleSheet(
            "color:%s; font-size:13px; background:transparent; padding:40px;"
            % theme.MUTED)
        self.empty_label.hide()

        systems = []
        for cls in self.classes:
            system = cls.get("system", "")
            if system and system not in systems:
                systems.append(system)
        self.system_combo.addItems(systems)

        for cls in self.classes:
            card = widgets.GalleryCard(cls)
            card.clicked.connect(self.open_detail)
            card.hide()
            self._cards[cls.get("id", "")] = card
        self._apply_filter()

    def _build_filters(self):
        card = widgets.Card(padding=12, spacing=0)
        card.setFixedHeight(66)
        row = QHBoxLayout()
        row.setContentsMargins(2, 0, 2, 0)
        row.setSpacing(10)
        self.search = widgets.SearchLineEdit("搜索类别名称 / 英文名 / 系统…")
        self.search.setFixedWidth(330)
        self.search.textChanged.connect(self._apply_filter)
        self.system_combo = widgets.ComboBox()
        self.system_combo.addItem("全部系统")
        self.system_combo.setFixedWidth(172)
        self.system_combo.currentIndexChanged.connect(self._apply_filter)
        self.filter_count = QLabel("显示 %d / %d" % (len(self.classes), len(self.classes)))
        self.filter_count.setStyleSheet(
            "color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        row.addWidget(self.search)
        row.addWidget(self.system_combo)
        row.addWidget(self.filter_count)
        row.addStretch(1)
        card.add_layout(row)
        return card

    # ---------------- 过滤 / 布局 ----------------
    def _filtered(self):
        query = self.search.text().strip().lower()
        system = self.system_combo.currentText()
        result = []
        for cls in self.classes:
            if system and system != "全部系统" and cls.get("system") != system:
                continue
            if query:
                blob = " ".join([
                    cls.get("name", ""), cls.get("en", ""),
                    cls.get("system", ""), cls.get("id", ""),
                ]).lower()
                if query not in blob:
                    continue
            result.append(cls)
        return result

    def _apply_filter(self):
        self._visible = self._filtered()
        self.filter_count.setText("显示 %d / %d" % (len(self._visible), len(self.classes)))
        self._relayout()

    def _relayout(self):
        if not hasattr(self, "grid"):
            return
        for card in self._cards.values():
            self.grid.removeWidget(card)
            card.hide()
        self.grid.removeWidget(self.empty_label)
        self.empty_label.hide()

        width = self.scroll.viewport().width() if hasattr(self, "scroll") else 1000
        cols = 4 if width >= 920 else 3 if width >= 640 else 2
        cols = max(2, min(4, cols))
        self._cols = cols
        for i, cls in enumerate(self._visible):
            card = self._cards.get(cls.get("id", ""))
            if card is None:
                continue
            self.grid.addWidget(card, i // cols, i % cols)
            card.show()
        for col in range(4):
            self.grid.setColumnStretch(col, 1 if col < cols else 0)
        if not self._visible:
            self.grid.addWidget(self.empty_label, 0, 0, 1, max(1, cols))
            self.empty_label.show()

    def resizeEvent(self, event):
        super(GalleryPage, self).resizeEvent(event)
        if hasattr(self, "scroll"):
            QTimer.singleShot(0, self._relayout)

    def showEvent(self, event):
        super(GalleryPage, self).showEvent(event)
        self.start_thumbnails()
        QTimer.singleShot(0, self._relayout)

    # ---------------- 缩略图 ----------------
    def start_thumbnails(self):
        if self._thumbs_started:
            return
        self._thumbs_started = True
        items = [(cls.get("id", ""), gallery_image_path(cls.get("id", "")))
                 for cls in self.classes]
        if not any(path for _, path in items):
            return
        worker = ThumbnailWorker(items, parent=self)
        worker.thumb.connect(self._on_thumb)
        worker.finished.connect(self._on_thumb_finished)
        self._thumb_worker = worker
        worker.start()

    def _on_thumb(self, class_id, data):
        card = self._cards.get(class_id)
        if card is None:
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            self._thumbs[class_id] = pixmap
            card.set_thumb(pixmap)

    def _on_thumb_finished(self):
        worker = self.sender()
        if worker is not None:
            worker.deleteLater()
        if self._thumb_worker is worker:
            self._thumb_worker = None

    # ---------------- 详情 ----------------
    def _class_by_id(self, class_id):
        for cls in self.classes:
            if cls.get("id") == class_id:
                return cls
        return None

    def make_detail_dialog(self, class_id):
        cls = self._class_by_id(class_id)
        if cls is None:
            return None
        return KnowledgeDialog(cls, self._thumbs.get(class_id), self.classes, self)

    def open_detail(self, class_id):
        dialog = self.make_detail_dialog(class_id)
        if dialog is not None:
            dialog.exec_()

    def shutdown(self):
        if self._thumb_worker is not None and self._thumb_worker.isRunning():
            self._thumb_worker.requestInterruption()
            if not self._thumb_worker.wait(3000):
                self._thumb_worker.terminate()
                self._thumb_worker.wait(1000)


class KnowledgeDialog(QDialog):
    """类别图鉴详情：完整知识卡。"""

    def __init__(self, cls, pixmap=None, all_classes=None, parent=None):
        super(KnowledgeDialog, self).__init__(parent)
        self.cls = cls
        self.setWindowTitle("类别知识卡 · %s" % cls.get("name", ""))
        self.resize(940, 720)
        self.setMinimumSize(780, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(18)
        thumb = widgets.ThumbWidget(cls.get("id", ""), cls.get("name", ""),
                                    cls.get("system", ""))
        thumb.setFixedSize(270, 158)
        if pixmap is not None:
            thumb.set_pixmap(pixmap)
        info = QVBoxLayout()
        info.setSpacing(7)
        name = QLabel(cls.get("name", "--"))
        name.setWordWrap(True)
        name.setStyleSheet(
            "color:%s; font-size:25px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        info.addWidget(name)
        meta = QHBoxLayout()
        meta.setSpacing(8)
        meta.addWidget(widgets.Tag(cls.get("system", "未分类"),
                                   theme.system_color(cls.get("system", "")), 11))
        en = QLabel(cls.get("en", ""))
        en.setStyleSheet("color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        meta.addWidget(en)
        meta.addStretch(1)
        info.addLayout(meta)
        class_id = QLabel("类别 ID · %s" % cls.get("id", "--"))
        class_id.setStyleSheet(
            "color:%s; font-size:10px; font-family:'Consolas'; background:transparent;"
            % theme.FAINT)
        info.addWidget(class_id)
        info.addStretch(1)
        header.addWidget(thumb)
        header.addLayout(info, 1)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("transparentPage")
        v = QVBoxLayout(content)
        v.setContentsMargins(2, 2, 10, 2)
        v.setSpacing(12)

        v.addWidget(widgets.section_label("定义"))
        v.addWidget(widgets.wrapped_label(cls.get("definition") or "暂无定义。", 13))
        v.addWidget(widgets.hline())

        v.addWidget(widgets.section_label("镜下特征"))
        micro = cls.get("microscopy") or []
        if micro:
            for text in micro:
                v.addWidget(widgets.bullet_label(text))
        else:
            v.addWidget(widgets.wrapped_label("暂无记录。", 12, theme.MUTED))
        v.addWidget(widgets.hline())

        v.addWidget(widgets.section_label("鉴别诊断"))
        diff = cls.get("differential") or []
        if diff:
            for text in diff:
                v.addWidget(widgets.bullet_label(text))
        else:
            v.addWidget(widgets.wrapped_label("暂无记录。", 12, theme.MUTED))
        v.addWidget(widgets.hline())

        slide_row = QHBoxLayout()
        slide_row.setSpacing(8)
        slide_row.addWidget(widgets.section_label("标本编号"))
        slides = cls.get("slide_no") or []
        if slides:
            for number in slides:
                slide_row.addWidget(widgets.Tag("切片 %s" % number, theme.SKY, 10))
        else:
            slide_row.addWidget(widgets.wrapped_label("—", 12, theme.MUTED))
        slide_row.addStretch(1)
        v.addLayout(slide_row)

        exam = cls.get("exam") or ""
        if exam:
            box = QFrame()
            box.setObjectName("warnBox")
            bv = QVBoxLayout(box)
            bv.setContentsMargins(14, 10, 14, 10)
            bv.setSpacing(4)
            title = QLabel("教学考点")
            title.setStyleSheet(
                "color:%s; font-size:11px; font-weight:bold; background:transparent;"
                % theme.WARN)
            bv.addWidget(title)
            bv.addWidget(widgets.wrapped_label(exam, 12, theme.TEXT))
            v.addWidget(box)

        similar = [c for c in (all_classes or [])
                   if c.get("system") == cls.get("system")
                   and c.get("id") != cls.get("id")]
        if similar:
            v.addWidget(widgets.section_label("同系统类别提示"))
            v.addWidget(widgets.wrapped_label(
                "以下类别与本类别同属「%s」，注意结合镜下结构鉴别："
                % cls.get("system", ""), 11, theme.MUTED))
            tags = QHBoxLayout()
            tags.setSpacing(6)
            for item in similar[:6]:
                tags.addWidget(widgets.Tag(item.get("name", ""),
                                           theme.system_color(item.get("system")), 10))
            tags.addStretch(1)
            v.addLayout(tags)
        v.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        note = QLabel("知识卡用于病理教学复习，实际诊断请以病理医师意见为准")
        note.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        footer.addWidget(note)
        footer.addStretch(1)
        self.copy_btn = make_button("复制知识卡", None, 36)
        self.copy_btn.clicked.connect(self._copy_card)
        close_btn = make_button("关闭", "primary", 36, 90)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(self.copy_btn)
        footer.addWidget(close_btn)
        root.addLayout(footer)

    def _copy_card(self):
        cls = self.cls
        lines = [cls.get("name", ""), "系统：%s" % cls.get("system", ""),
                 "", "定义：%s" % cls.get("definition", ""), "", "镜下特征："]
        lines += ["- %s" % item for item in (cls.get("microscopy") or [])]
        lines += ["", "鉴别诊断："]
        lines += ["- %s" % item for item in (cls.get("differential") or [])]
        slides = cls.get("slide_no") or []
        lines += ["", "标本编号：%s" % ("、".join(str(s) for s in slides) or "--")]
        if cls.get("exam"):
            lines += ["", "教学考点：%s" % cls["exam"]]
        QApplication.clipboard().setText("\n".join(lines))
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText("复制知识卡"))


# ==========================================================================
# 热力图对话框
# ==========================================================================
def _heat_color(t):
    t = max(0.0, min(1.0, float(t)))
    stops = [(0.0, (56, 189, 248)), (0.42, (251, 191, 36)),
             (0.74, (251, 146, 60)), (1.0, (248, 113, 113))]
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t <= t1:
            f = (t - t0) / max(1e-9, t1 - t0)
            return QColor(int(c0[0] + (c1[0] - c0[0]) * f),
                          int(c0[1] + (c1[1] - c0[1]) * f),
                          int(c0[2] + (c1[2] - c0[2]) * f))
    return QColor(*stops[-1][1])


def make_heatmap_pixmap(base_pixmap, heat_data):
    """把 occlusion_heatmap 的 grid/heat 渲染成半透明覆盖层。"""
    if base_pixmap is None or base_pixmap.isNull():
        return QPixmap()
    grid = int(heat_data.get("grid", 7))
    heat = np.asarray(heat_data.get("heat") or [], dtype=np.float64)
    if heat.shape != (grid, grid):
        side = int(round(np.sqrt(max(1, heat.size))))
        if side <= 0 or side * side != heat.size:
            return base_pixmap
        grid = side
        heat = heat.reshape(grid, grid)
    overlay = QImage(grid, grid, QImage.Format_ARGB32)
    for y in range(grid):
        for x in range(grid):
            value = float(heat[y][x])
            color = _heat_color(value)
            color.setAlpha(int(8 + 205 * (max(0.0, value) ** 1.25)))
            overlay.setPixelColor(x, y, color)
    scaled = overlay.scaled(base_pixmap.size(), Qt.IgnoreAspectRatio,
                            Qt.SmoothTransformation)
    out = QPixmap(base_pixmap.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.drawPixmap(0, 0, base_pixmap)
    p.fillRect(out.rect(), QColor(4, 10, 20, 52))
    p.setOpacity(0.92)
    p.drawImage(0, 0, scaled)
    p.end()
    return out


class HeatmapView(QWidget):
    def __init__(self, pixmap, parent=None):
        super(HeatmapView, self).__init__(parent)
        self._pixmap = pixmap
        self.setMinimumSize(460, 340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = widgets.rounded_path(rect, 10)
        p.fillPath(path, QColor("#0A1220"))
        p.save()
        p.setClipPath(path)
        widgets.draw_contain(p, rect.adjusted(8, 8, -8, -8), self._pixmap, 8)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(45, 212, 191, 65), 1.1))
        p.drawPath(path)
        p.end()


class HeatLegend(QWidget):
    def __init__(self, parent=None):
        super(HeatLegend, self).__init__(parent)
        self.setFixedHeight(10)
        self.setMinimumWidth(160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 1, self.width(), self.height() - 2)
        grad = QLinearGradient(0, 0, self.width(), 0)
        for i in range(11):
            t = i / 10.0
            color = _heat_color(t)
            grad.setColorAt(t, color)
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(rect, 4, 4)
        p.end()


class HeatmapDialog(QDialog):
    def __init__(self, base_pixmap, heat_data, class_name, image_label,
                 system_color=None, parent=None):
        super(HeatmapDialog, self).__init__(parent)
        self.setWindowTitle("遮挡敏感度热力图 · %s" % class_name)
        self.resize(980, 760)
        self.setMinimumSize(800, 620)
        self.class_name = class_name
        self.heat_data = heat_data
        self.composite = make_heatmap_pixmap(base_pixmap, heat_data)
        self.result_note = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(4)
        title = QLabel("遮挡敏感度热力图")
        title.setStyleSheet(
            "color:%s; font-size:20px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        subtitle = QLabel("将图像按 7×7 网格逐块遮挡，颜色越暖表示该区域被遮挡后目标类别概率下降越多")
        subtitle.setStyleSheet(
            "color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        left.addWidget(title)
        left.addWidget(subtitle)
        header.addLayout(left, 1)
        header.addWidget(widgets.Tag(class_name,
                                     system_color or theme.ACCENT, 11))
        root.addLayout(header)

        self.view = HeatmapView(self.composite)
        root.addWidget(self.view, 1)

        legend = QHBoxLayout()
        legend.setSpacing(8)
        low = QLabel("低关注")
        low.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.MUTED)
        high = QLabel("高关注")
        high.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.DANGER)
        self.base_label = QLabel("原始置信度 %.1f%%" %
                                 (float(heat_data.get("base_prob", 0.0)) * 100.0))
        self.base_label.setStyleSheet(
            "color:%s; font-size:10px; font-family:'Consolas'; background:transparent;"
            % theme.FAINT)
        legend.addWidget(low)
        legend.addWidget(HeatLegend(), 1)
        legend.addWidget(high)
        legend.addSpacing(10)
        legend.addWidget(self.base_label)
        root.addLayout(legend)

        note = QLabel(
            "说明：热力图基于遮挡敏感度计算，反映模型在该输入上的关注区域，"
            "仅作为教学与结果复核的辅助参考，不代表病理学诊断依据。")
        note.setWordWrap(True)
        note.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        root.addWidget(note)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.save_note = QLabel("")
        self.save_note.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.MUTED)
        footer.addWidget(self.save_note, 1)
        save_btn = make_button("保存热力图…", "sky", 36, 120)
        save_btn.clicked.connect(self._save)
        close_btn = make_button("关闭", "primary", 36, 90)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(save_btn)
        footer.addWidget(close_btn)
        root.addLayout(footer)

    def _save(self):
        if self.composite.isNull():
            return
        default_dir = os.path.join(PROJECT_ROOT, "work")
        if not os.path.isdir(default_dir):
            default_dir = os.path.expanduser("~")
        default_path = os.path.join(
            default_dir, "遮挡热力图_%s_%s.png" %
            (safe_filename(self.class_name), stamp_text()))
        path, _ = QFileDialog.getSaveFileName(
            self, "保存热力图", default_path, "PNG 图片 (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if self.composite.save(path, "PNG"):
            self.save_note.setText("已保存：%s" % path)
        else:
            self.save_note.setText("保存失败，请更换路径后重试")


# ==========================================================================
# 关于系统页
# ==========================================================================
class AboutPage(BasePage):
    def __init__(self, recognizer, parent=None):
        super(AboutPage, self).__init__(parent)
        self.recognizer = recognizer
        self.mock = bool(getattr(recognizer, "is_mock", False))
        self.meta = load_meta()

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(14)
        header = widgets.PageHeader(
            "关于系统",
            "模型架构、评测指标与数据集说明")
        header.add_right(widgets.Tag("v1.1", theme.ACCENT, 10))
        header.add_right(widgets.Tag("Mock 演示" if self.mock else "模型已就绪",
                                     theme.WARN if self.mock else theme.ACCENT, 10))
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("transparentPage")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 0, 12, 8)
        v.setSpacing(14)
        v.addWidget(self._build_hero())
        v.addLayout(self._build_metrics())
        v.addWidget(self._build_architecture())
        v.addWidget(self._build_dataset())
        v.addWidget(self._build_disclaimer())
        footer = QLabel("PyQt5 5.15 · ONNX Runtime · Chinese-CLIP ViT-B/16 · PathoNova · 星辰 · 病理读片室 v1.1")
        footer.setAlignment(Qt.AlignCenter)
        footer.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        v.addWidget(footer)
        v.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

    def _build_hero(self):
        card = widgets.Card(padding=20, spacing=14)
        top = QHBoxLayout()
        top.setSpacing(16)
        logo = widgets.LogoWidget(64)
        info = QVBoxLayout()
        info.setSpacing(5)
        title = QLabel("SliceCLIP 病理切片多模态识别")
        title.setStyleSheet(
            "color:%s; font-size:22px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        subtitle = QLabel("Chinese-CLIP 双塔微调 · 26 类病变 · 视觉 / 文字晚期融合 · ONNX Runtime CPU 推理")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.MUTED)
        info.addWidget(title)
        info.addWidget(subtitle)
        top.addWidget(logo)
        top.addLayout(info, 1)
        card.add_layout(top)
        chips = QHBoxLayout()
        chips.setSpacing(7)
        for text, color in (
                ("Chinese-CLIP ViT-B/16", theme.ACCENT),
                ("26 类", theme.SKY),
                ("TTA 推理", theme.VIOLET),
                ("视觉 + 文字晚期融合", theme.WARN)):
            chips.addWidget(widgets.Tag(text, color, 10))
        chips.addStretch(1)
        card.add_layout(chips)
        description = QLabel(
            "系统面向病理学教学场景：输入手机拍摄的 H&E 染色教学切片照片，"
            "通过图像塔与中文文本塔提取特征，经分类头输出 26 个病变类别的概率，"
            "并给出类别知识卡、批量统计与遮挡敏感度热力图，辅助学生理解镜下结构与诊断要点。")
        description.setWordWrap(True)
        description.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.MUTED)
        card.add(description)
        return card

    def _build_metrics(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        top1 = metric("top1", self.meta)
        top3 = metric("top3", self.meta)
        macro_f1 = metric("macro_f1", self.meta)
        has_eval = bool(self.meta.get("eval")) or top1 is not None
        sub = ("来自 models/final/meta.json" if has_eval
               else "暂无 eval 指标，模型训练完成后自动读取")
        cards = [
            widgets.StatCard("Top-1 准确率", format_percent(top1),
                             theme.ACCENT if top1 is not None else theme.MUTED, sub),
            widgets.StatCard("Top-3 准确率", format_percent(top3),
                             theme.SKY if top3 is not None else theme.MUTED, sub),
            widgets.StatCard("宏平均 F1", format_percent(macro_f1),
                             theme.WARN if macro_f1 is not None else theme.MUTED, sub),
        ]
        for card in cards:
            row.addWidget(card, 1)
        return row

    def _build_architecture(self):
        card = widgets.Card(padding=20, spacing=14)
        card.add_title("模型架构", "图像塔 + 中文文本塔 + 图文对比学习 + 分类头")
        alpha = self.meta.get("alpha", 0.55)
        beta = self.meta.get("beta", 0.45)
        try:
            alpha = float(alpha)
            beta = float(beta)
        except Exception:
            alpha, beta = 0.55, 0.45
        diagram = widgets.ArchDiagram(alpha, beta)
        card.add(diagram)
        card.add(widgets.hline())
        items = [
            "图像塔：Chinese-CLIP ViT-B/16（OFA-Sys/chinese-clip-vit-base-patch16），"
            "输入 224×224 的 H&E 切片图像，输出 512 维视觉特征。",
            "文本塔：中文 CLIP 文本编码器，用 26 个类别的中文名称与镜下特征提示词"
            "构建语义锚点，为分类提供文字先验。",
            "训练目标：图文对比学习（InfoNCE）+ 图像分类交叉熵 + 标签平滑，"
            "在课程采集的 656 张切片照片上微调。",
            "融合策略：视觉 / 文字晚期融合（α=%.2f，β=%.2f，来自 meta.json），"
            "分类头输出 26 类概率并展示 Top-5。" % (alpha, beta),
            "推理引擎：ONNX Runtime（CPUExecutionProvider），支持 TTA 与 "
            "7×7 遮挡敏感度热力图。",
        ]
        for item in items:
            card.add(widgets.bullet_label(item))
        return card

    @staticmethod
    def _data_stat(value, caption):
        frame = QFrame()
        frame.setObjectName("subCard")
        frame.setMinimumHeight(72)
        v = QVBoxLayout(frame)
        v.setContentsMargins(14, 9, 14, 9)
        v.setSpacing(2)
        val = QLabel(value)
        val.setStyleSheet(
            "color:%s; font-size:21px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        cap = QLabel(caption)
        cap.setStyleSheet("color:%s; font-size:10px; background:transparent;" % theme.MUTED)
        v.addWidget(val)
        v.addWidget(cap)
        return frame

    def _build_dataset(self):
        card = widgets.Card(padding=20, spacing=12)
        card.add_title("数据集", "课程采集 · 教学切片照片")
        row = QHBoxLayout()
        row.setSpacing(10)
        for value, caption in (
                ("656 张", "H&E 教学切片照片"),
                ("26 类", "病变类别 · 11 系统"),
                ("16 位", "学生拍摄"),
                ("70/15/15", "训练 / 验证 / 测试")):
            row.addWidget(self._data_stat(value, caption), 1)
        card.add_layout(row)
        description = QLabel(
            "数据由 16 位学生使用手机或相机拍摄病理实验课 H&E 染色切片，"
            "覆盖循环障碍、炎症、修复、肿瘤、呼吸、消化、泌尿、心血管等 11 个系统，"
            "共 26 个病变类别、656 张标注图像。数据按 70/15/15 分层划分，"
            "并做了去重、低质量剔除与类别平衡，图像为教学切片局部视野而非全切片扫描（WSI）。")
        description.setWordWrap(True)
        description.setStyleSheet(
            "color:%s; font-size:12px; background:transparent;" % theme.MUTED)
        card.add(description)
        return card

    def _build_disclaimer(self):
        box = QFrame()
        box.setObjectName("warnBox")
        v = QVBoxLayout(box)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(6)
        title = QLabel("免责声明")
        title.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold; background:transparent;"
            % theme.WARN)
        main = QLabel("本系统仅用于病理教学与切片识别辅助，不能替代病理医师诊断")
        main.setWordWrap(True)
        main.setStyleSheet(
            "color:%s; font-size:14px; font-weight:bold; background:transparent;"
            % theme.TEXT)
        sub = QLabel(
            "模型输出存在不确定性；临床或病理诊断必须以病理医师对切片的镜下诊断为准。"
            "当前模型未就绪时，界面使用 Mock 演示数据，不代表真实识别结果。")
        sub.setWordWrap(True)
        sub.setStyleSheet("color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        v.addWidget(title)
        v.addWidget(main)
        v.addWidget(sub)
        return box


# ==========================================================================
# HTML 报告
# ==========================================================================
REPORT_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$title</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 28px; background: #eef2f7; color: #0f172a;
         font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif; }
  .page { max-width: 920px; margin: 0 auto; background: #ffffff; border-radius: 14px;
          overflow: hidden; box-shadow: 0 12px 40px rgba(15,23,42,.10); }
  header { padding: 28px 34px 22px; color: #ffffff;
           background: linear-gradient(135deg, #0b1220 0%, #12333d 100%); }
  .brand { font-size: 12px; letter-spacing: 1px; color: #5eead4; text-transform: uppercase; }
  .brand span { color: #94a3b8; font-size: 10px; margin-left: 6px; letter-spacing: 0; }
  header h1 { margin: 8px 0 6px; font-size: 26px; font-weight: 700; }
  header .meta { color: #94a3b8; font-size: 11px; }
  .hero { display: flex; gap: 24px; padding: 26px 34px; border-bottom: 1px solid #e2e8f0; }
  .image { width: 360px; flex: none; }
  .image img { width: 100%; border-radius: 10px; border: 1px solid #dbe3ec; display: block; }
  .result { flex: 1; }
  .label { color: #64748b; font-size: 11px; letter-spacing: 1px; }
  .result h2 { margin: 4px 0 10px; font-size: 28px; }
  .system { display: inline-block; font-size: 12px; padding: 3px 10px; border-radius: 20px;
            background: #ecfeff; color: #0f766e; vertical-align: middle; margin-left: 6px; }
  .confidence { font-size: 40px; font-weight: 700; line-height: 1.1; }
  .confidence-label { color: #64748b; font-size: 11px; margin-bottom: 14px; }
  .file { color: #64748b; font-size: 11px; margin-top: 12px; word-break: break-all; }
  .warning { margin-top: 12px; background: #fffbeb; border: 1px solid #fde68a;
             color: #92400e; border-radius: 8px; padding: 8px 10px; font-size: 12px; }
  .warning:empty { display: none; }
  section { padding: 24px 34px; border-bottom: 1px solid #e2e8f0; }
  h3 { margin: 0 0 12px; font-size: 15px; color: #0f172a; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th { text-align: left; color: #64748b; font-size: 11px; font-weight: 600;
       border-bottom: 1px solid #e2e8f0; padding: 8px; }
  td { padding: 8px; border-bottom: 1px solid #f1f5f9; }
  tr.top td { background: #f0fdfa; }
  .num { text-align: right; font-family: Consolas, monospace; font-weight: 700; }
  .bar { height: 7px; background: #e2e8f0; border-radius: 4px; overflow: hidden; }
  .bar span { display: block; height: 100%; border-radius: 4px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 24px 34px;
          border-bottom: 1px solid #e2e8f0; }
  .card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px; }
  .card h3 { margin: 0 0 8px; font-size: 13px; color: #0f766e; }
  .card p { margin: 0; font-size: 12px; line-height: 1.75; color: #334155; }
  ul { margin: 0; padding-left: 18px; }
  li { margin: 3px 0; font-size: 12px; line-height: 1.7; color: #334155; }
  .slide { color: #0369a1; font-weight: 600; }
  footer { padding: 16px 34px 20px; color: #94a3b8; font-size: 10px; line-height: 1.7; }
  @media print { body { background: #fff; padding: 0; } .page { box-shadow: none; border-radius: 0; } }
</style>
</head>
<body>
<div class="page">
  <header>
    <div class="brand">PathoNova <span>星辰 · 病理读片室 v1.1</span></div>
    <h1>病理切片智能识别报告</h1>
    <div class="meta">生成时间：$generated_at · 模型：$model_note</div>
  </header>
  <div class="hero">
    <div class="image"><img src="data:image/jpeg;base64,$image_b64" alt="切片图像"></div>
    <div class="result">
      <div class="label">首选类别</div>
      <h2>$class_name<span class="system">$system</span></h2>
      <div class="confidence" style="color:$conf_color">$confidence</div>
      <div class="confidence-label">模型置信度</div>
      <div class="file">图像：$file_name · $dims</div>
      <div class="warning">$warning</div>
    </div>
  </div>
  <section>
    <h3>Top-5 概率</h3>
    <table>
      <thead><tr><th style="width:40px">#</th><th>类别</th><th>系统</th>
      <th style="width:34%">概率</th><th style="width:70px">数值</th></tr></thead>
      <tbody>$prob_rows</tbody>
    </table>
  </section>
  <div class="grid">
    <div class="card"><h3>定义</h3><p>$definition</p></div>
    <div class="card"><h3>镜下特征</h3><ul>$microscopy</ul></div>
    <div class="card"><h3>鉴别诊断</h3><ul>$differential</ul></div>
    <div class="card"><h3>标本编号</h3><p class="slide">$slide_no</p>
      <h3 style="margin-top:14px">教学考点</h3><p>$exam</p></div>
  </div>
  <footer>本报告由「PathoNova · 星辰 · 病理读片室 v1.1」自动生成，仅用于病理教学与切片识别辅助，
  不能替代病理医师诊断。模型输出存在不确定性，临床诊断请以病理医师镜下诊断为准。</footer>
</div>
</body>
</html>
""")


def build_report_html(result, image_label, dims, image_jpeg, is_mock):
    top = result.get("top") or []
    best = top[0]
    prob = float(best.get("prob", 0.0))
    conf_color = theme.prob_color(prob)
    warning = ""
    if prob < 0.45:
        warning = "置信度较低，建议结合镜下结构人工复核。"
    rows = []
    for i, item in enumerate(top):
        p = float(item.get("prob", 0.0))
        color = theme.prob_color(p)
        row_class = ' class="top"' if i == 0 else ""
        rows.append(
            '<tr%s><td>%d</td><td>%s</td><td>%s</td>'
            '<td><div class="bar"><span style="width:%.1f%%;background:%s"></span></div></td>'
            '<td class="num" style="color:%s">%.1f%%</td></tr>'
            % (row_class, i + 1, html_lib.escape(item.get("name", "--")),
               html_lib.escape(item.get("system", "--")), p * 100.0, color, color,
               p * 100.0))
    micro = "".join("<li>%s</li>" % html_lib.escape(text)
                    for text in (best.get("microscopy") or [])) or "<li>暂无记录</li>"
    diff = "".join("<li>%s</li>" % html_lib.escape(text)
                   for text in (best.get("differential") or [])) or "<li>暂无记录</li>"
    slides = "、".join(str(s) for s in (best.get("slide_no") or [])) or "—"
    dims_text = ("%d × %d px" % dims) if dims else "--"
    image_b64 = base64.b64encode(image_jpeg or b"").decode("ascii")
    model_note = ("Mock 演示数据（模型未就绪）" if is_mock
                  else "SliceCLIP ViT-B/16 · ONNX Runtime")
    return REPORT_TEMPLATE.substitute(
        title=html_lib.escape("病理切片智能识别报告 · %s" % best.get("name", "")),
        generated_at=now_text(),
        model_note=html_lib.escape(model_note),
        image_b64=image_b64,
        class_name=html_lib.escape(best.get("name", "--")),
        system=html_lib.escape(best.get("system", "--")),
        confidence="%.1f%%" % (prob * 100.0),
        conf_color=conf_color,
        file_name=html_lib.escape(image_label or "--"),
        dims=dims_text,
        warning=html_lib.escape(warning),
        prob_rows="\n".join(rows),
        definition=html_lib.escape(best.get("definition") or "暂无定义。"),
        microscopy=micro,
        differential=diff,
        slide_no=html_lib.escape(slides),
        exam=html_lib.escape(best.get("exam") or "—"),
    )
