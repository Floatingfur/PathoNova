# -*- coding: utf-8 -*-
"""可复用界面控件：卡片、导航、概率条、拖拽预览、图鉴卡片等。

所有绘图均使用 QPainter，保持与深色医学主题一致；不依赖任何
PyQt5 之外的 GUI 库。
"""
import math

from PyQt5.QtCore import (Qt, QRectF, QPointF, QSize, QTimer, pyqtSignal)
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QIcon, QImage,
                         QLinearGradient, QPainter, QPainterPath, QPen,
                         QPixmap, QRadialGradient)
from PyQt5.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QSizePolicy, QVBoxLayout,
                             QWidget)

from gui import theme


# ==========================================================================
# 基础绘制工具
# ==========================================================================
def rounded_path(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), float(radius), float(radius))
    return path


def draw_cover(painter, rect, pixmap, radius=8.0):
    """以 cover 方式绘制圆角图片（等比填满并居中裁剪）。"""
    if pixmap is None or pixmap.isNull():
        return
    rect = QRectF(rect)
    path = rounded_path(rect, radius)
    painter.save()
    painter.setClipPath(path)
    scaled = pixmap.scaled(rect.size().toSize(), Qt.KeepAspectRatioByExpanding,
                           Qt.SmoothTransformation)
    x = rect.x() + (rect.width() - scaled.width()) / 2.0
    y = rect.y() + (rect.height() - scaled.height()) / 2.0
    painter.drawPixmap(QPointF(x, y), scaled)
    painter.restore()


def draw_contain(painter, rect, pixmap, radius=8.0):
    """以 contain 方式绘制圆角图片（等比完整显示）。"""
    if pixmap is None or pixmap.isNull():
        return
    rect = QRectF(rect)
    scaled = pixmap.scaled(rect.size().toSize(), Qt.KeepAspectRatio,
                           Qt.SmoothTransformation)
    target = QRectF(rect.x() + (rect.width() - scaled.width()) / 2.0,
                    rect.y() + (rect.height() - scaled.height()) / 2.0,
                    scaled.width(), scaled.height())
    path = rounded_path(rect, radius)
    painter.save()
    painter.setClipPath(path)
    painter.drawPixmap(target.topLeft(), scaled)
    painter.restore()


def draw_arrow(painter, start, end, color, width=1.4, head=6.0):
    """直线箭头。"""
    painter.save()
    pen = QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawLine(start, end)
    angle = math.atan2(end.y() - start.y(), end.x() - start.x())
    p1 = QPointF(end.x() - head * math.cos(angle - 0.42),
                 end.y() - head * math.sin(angle - 0.42))
    p2 = QPointF(end.x() - head * math.cos(angle + 0.42),
                 end.y() - head * math.sin(angle + 0.42))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    path = QPainterPath(end)
    path.lineTo(p1)
    path.lineTo(p2)
    path.closeSubpath()
    painter.drawPath(path)
    painter.restore()


def hline():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background-color: %s; border: none;" % theme.BORDER)
    return line


def section_label(text):
    lab = QLabel(text)
    lab.setStyleSheet("color:%s; font-size:12px; font-weight:bold; background:transparent;"
                      % theme.MUTED)
    return lab


def bullet_label(text, color=None):
    color = color or theme.ACCENT
    lab = QLabel("•  " + text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color:%s; font-size:12px; background:transparent;"
                      % theme.TEXT)
    return lab


def wrapped_label(text, size=12, color=None, bold=False):
    color = color or theme.TEXT
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color:%s; font-size:%dpx; font-weight:%s; background:transparent;"
                      % (color, size, "bold" if bold else "normal"))
    return lab


def make_tag(text, color=None, size=11):
    return Tag(text, color or theme.ACCENT, size)


def make_app_icon(size=64):
    """由 LogoWidget 渲染的应用图标。"""
    logo = LogoWidget(size)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    logo.render(pixmap)
    return QIcon(pixmap)


def search_icon():
    """放大镜图标（QIcon）。"""
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(theme.MUTED), 2.2, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(5, 5, 15, 15))
    p.drawLine(QPointF(18, 18), QPointF(26, 26))
    p.end()
    return QIcon(pm)


def _nav_glyph(painter, kind, rect, color):
    """画 18×18 的线性图标。"""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    if kind == "single":
        painter.drawRoundedRect(QRectF(x + 2, y + 2.5, w - 4, h - 5), 3, 3)
        painter.drawEllipse(QPointF(x + 6.2, y + 6.4), 1.7, 1.7)
        path = QPainterPath(QPointF(x + 3, y + h - 4))
        path.lineTo(x + w * 0.42, y + h * 0.42)
        path.lineTo(x + w * 0.60, y + h * 0.62)
        path.lineTo(x + w * 0.74, y + h * 0.48)
        path.lineTo(x + w - 3, y + h - 4)
        painter.drawPath(path)
    elif kind == "batch":
        for i, off in enumerate((5.0, 2.5, 0.0)):
            painter.setOpacity(0.45 + 0.27 * i)
            painter.drawRoundedRect(QRectF(x + 2 + off, y + 2 + off,
                                           w - 6, h - 7), 2.5, 2.5)
        painter.setOpacity(1.0)
    elif kind == "gallery":
        gap = 2.4
        bw = (w - 4 - gap) / 2.0
        bh = (h - 4 - gap) / 2.0
        for row in range(2):
            for col in range(2):
                painter.drawRoundedRect(
                    QRectF(x + 2 + col * (bw + gap), y + 2 + row * (bh + gap),
                           bw, bh), 2, 2)
    elif kind == "about":
        painter.drawEllipse(QRectF(x + 2, y + 2, w - 4, h - 4))
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(x + w / 2.0, y + 5.6), 1.2, 1.2)
        painter.setPen(pen)
        painter.drawLine(QPointF(x + w / 2.0, y + 8.6), QPointF(x + w / 2.0, y + h - 5))
    painter.restore()


def draw_scan_glyph(painter, center, size, color):
    """扫描/图像占位图标。"""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    c = QPointF(center)
    half = size / 2.0
    painter.setPen(QPen(QColor(color), max(1.6, size / 28.0), Qt.SolidLine,
                        Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    arm = size * 0.27
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        x = c.x() + sx * half
        y = c.y() + sy * half
        painter.drawLine(QPointF(x, y), QPointF(x - sx * arm, y))
        painter.drawLine(QPointF(x, y), QPointF(x, y - sy * arm))
    # 内部照片
    inner = QRectF(c.x() - size * 0.24, c.y() - size * 0.19,
                   size * 0.48, size * 0.38)
    painter.setPen(QPen(QColor(color), 1.3))
    painter.drawRoundedRect(inner, 2.5, 2.5)
    painter.drawEllipse(QPointF(inner.left() + inner.width() * 0.28,
                                inner.top() + inner.height() * 0.32), 1.8, 1.8)
    path = QPainterPath(QPointF(inner.left() + 2, inner.bottom() - 2))
    path.lineTo(inner.left() + inner.width() * 0.42, inner.top() + inner.height() * 0.40)
    path.lineTo(inner.left() + inner.width() * 0.60, inner.top() + inner.height() * 0.62)
    path.lineTo(inner.left() + inner.width() * 0.76, inner.top() + inner.height() * 0.44)
    path.lineTo(inner.right() - 2, inner.bottom() - 2)
    painter.drawPath(path)
    painter.restore()


# ==========================================================================
# 基础容器
# ==========================================================================
class Card(QFrame):
    """标准卡片：14px 圆角、18px 内边距。"""

    def __init__(self, parent=None, padding=18, spacing=12):
        super(Card, self).__init__(parent)
        self.setObjectName("card")
        self.vbox = QVBoxLayout(self)
        self.vbox.setContentsMargins(padding, padding, padding, padding)
        self.vbox.setSpacing(spacing)

    def add(self, widget, stretch=0):
        self.vbox.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout, stretch=0):
        self.vbox.addLayout(layout, stretch)
        return layout

    def add_title(self, text, hint=None):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        label = QLabel(text)
        label.setObjectName("cardTitle")
        h.addWidget(label)
        h.addStretch(1)
        self._title_label = label
        if hint:
            hint_label = QLabel(hint)
            hint_label.setObjectName("muted")
            h.addWidget(hint_label)
            self._hint_label = hint_label
        self.vbox.addWidget(row)
        return row


class PageHeader(QWidget):
    """页面标题区。"""

    def __init__(self, title, subtitle="", parent=None):
        super(PageHeader, self).__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(2, 2, 2, 0)
        h.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("pageTitle")
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("pageSubtitle")
        left.addWidget(self.title_label)
        left.addWidget(self.subtitle_label)
        h.addLayout(left)
        h.addStretch(1)
        self.right_layout = QHBoxLayout()
        self.right_layout.setSpacing(8)
        h.addLayout(self.right_layout)

    def add_right(self, widget):
        self.right_layout.addWidget(widget)
        return widget


class LogoWidget(QWidget):
    """侧栏圆形显微镜 / 切片 Logo。"""

    def __init__(self, size=44, parent=None):
        super(LogoWidget, self).__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        outer = QRectF(0.8, 0.8, w - 1.6, h - 1.6)

        grad = QRadialGradient(QPointF(w * 0.35, h * 0.30), w * 0.85)
        grad.setColorAt(0.0, QColor("#17323F"))
        grad.setColorAt(0.65, QColor("#0E1B2C"))
        grad.setColorAt(1.0, QColor("#0A1220"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 0))
        p.drawPath(rounded_path(outer, w / 2.0))
        p.fillPath(rounded_path(outer, w / 2.0), QColor(0, 0, 0, 0))
        p.setBrush(grad)
        p.drawEllipse(outer)

        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(45, 212, 191, 195), 1.4))
        p.drawEllipse(outer)
        p.setPen(QPen(QColor(45, 212, 191, 42), 1.0))
        p.drawEllipse(outer.adjusted(3.5, 3.5, -3.5, -3.5))

        # 显微镜轮廓
        pen = QPen(QColor(theme.ACCENT), max(1.5, w / 30.0), Qt.SolidLine,
                   Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(w * 0.26, h * 0.78), QPointF(w * 0.70, h * 0.78))
        p.drawLine(QPointF(w * 0.32, h * 0.78), QPointF(w * 0.32, h * 0.55))
        p.drawLine(QPointF(w * 0.27, h * 0.61), QPointF(w * 0.56, h * 0.61))
        p.drawLine(QPointF(w * 0.48, h * 0.61), QPointF(w * 0.48, h * 0.50))
        arm = QPainterPath(QPointF(w * 0.48, h * 0.50))
        arm.cubicTo(w * 0.64, h * 0.45, w * 0.66, h * 0.34, w * 0.61, h * 0.27)
        p.drawPath(arm)
        p.drawEllipse(QPointF(w * 0.60, h * 0.245), w * 0.065, w * 0.065)

        # 载玻片 + 细胞
        p.setPen(QPen(QColor("#F9A8D4"), max(1.8, w / 27.0), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(w * 0.35, h * 0.585), QPointF(w * 0.52, h * 0.585))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(244, 114, 182, 225))
        p.drawEllipse(QPointF(w * 0.39, h * 0.585), 1.7, 1.7)
        p.setBrush(QColor(192, 132, 252, 220))
        p.drawEllipse(QPointF(w * 0.45, h * 0.583), 1.4, 1.4)
        p.end()


class Tag(QLabel):
    """胶囊标签。"""

    def __init__(self, text="", color=None, size=11, parent=None):
        super(Tag, self).__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.set_tag(text, color or theme.ACCENT, size)

    def set_tag(self, text, color=None, size=11):
        color = color or theme.ACCENT
        self.setText(text)
        self.setStyleSheet(theme.tag_style(color, size=size))
        metrics = QFontMetrics(theme.make_font(size, bold=True))
        self.setMinimumWidth(metrics.horizontalAdvance(text) + 22)
        self.setFixedHeight(size + 12)
        return self


class NavButton(QPushButton):
    """侧栏导航按钮：左侧 3px 青绿指示条 + 矢量图标。"""

    def __init__(self, text, icon_kind, parent=None):
        super(NavButton, self).__init__(text, parent)
        self.icon_kind = icon_kind
        self.setObjectName("navButton")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(46)

    def paintEvent(self, event):
        super(NavButton, self).paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = theme.ACCENT if self.isChecked() else theme.MUTED
        if self.underMouse() and not self.isChecked():
            color = theme.TEXT
        _nav_glyph(p, self.icon_kind,
                   QRectF(16, (self.height() - 18) / 2.0, 18, 18), color)
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRectF(0, 12, 3, self.height() - 24), 1.5, 1.5)
        p.end()

    def enterEvent(self, event):
        super(NavButton, self).enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super(NavButton, self).leaveEvent(event)
        self.update()


class ComboBox(QComboBox):
    """深色下拉框（自绘箭头）。"""

    def __init__(self, parent=None):
        super(ComboBox, self).__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(38)

    def paintEvent(self, event):
        super(ComboBox, self).paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.MUTED), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x = self.width() - 18
        y = self.height() / 2.0 - 1
        p.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
        p.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))
        p.end()


class SearchLineEdit(QLineEdit):
    """带放大镜的搜索框。"""

    def __init__(self, placeholder="搜索…", parent=None):
        super(SearchLineEdit, self).__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.setFixedHeight(40)
        self.addAction(search_icon(), QLineEdit.LeadingPosition)


class ElidedLabel(QLabel):
    """超长文本自动省略（不撑破布局）。"""

    def __init__(self, text="", mode=Qt.ElideRight, parent=None):
        super(ElidedLabel, self).__init__(parent)
        self._full_text = ""
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text):
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._apply_elide()

    def _apply_elide(self):
        width = max(20, self.width() - 2)
        elided = self.fontMetrics().elidedText(self._full_text, self._mode, width)
        QLabel.setText(self, elided)

    def resizeEvent(self, event):
        super(ElidedLabel, self).resizeEvent(event)
        self._apply_elide()


# ==========================================================================
# 数据展示控件
# ==========================================================================
class StatCard(QFrame):
    """关于页指标卡。"""

    def __init__(self, caption, value="--", color=None, sub="", parent=None):
        super(StatCard, self).__init__(parent)
        color = color or theme.ACCENT
        self.setObjectName("statCard")
        self.setMinimumHeight(108)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 13, 16, 13)
        v.setSpacing(3)
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet(
            "color:%s; font-size:28px; font-weight:bold; background:transparent;" % color)
        caption_label = QLabel(caption)
        caption_label.setStyleSheet(
            "color:%s; font-size:12px; font-weight:bold; background:transparent;" % theme.MUTED)
        self.sub_label = QLabel(sub)
        self.sub_label.setWordWrap(True)
        self.sub_label.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        v.addWidget(self.value_label)
        v.addWidget(caption_label)
        v.addWidget(self.sub_label)
        v.addStretch(1)

    def set_value(self, value, color=None):
        self.value_label.setText(value)
        if color:
            self.value_label.setStyleSheet(
                "color:%s; font-size:28px; font-weight:bold; background:transparent;" % color)

    def set_sub(self, text):
        self.sub_label.setText(text)


class MiniStat(QFrame):
    """工具栏下方的紧凑统计块。"""

    def __init__(self, caption, value="0", color=None, parent=None):
        super(MiniStat, self).__init__(parent)
        color = color or theme.TEXT
        self.setObjectName("subCard")
        self.setFixedHeight(38)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 0, 12, 0)
        h.setSpacing(8)
        cap = QLabel(caption)
        cap.setStyleSheet("color:%s; font-size:11px; background:transparent;" % theme.MUTED)
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet(
            "color:%s; font-size:14px; font-weight:bold; background:transparent;" % color)
        h.addWidget(cap)
        h.addStretch(1)
        h.addWidget(self.value_label)

    def set_value(self, value, color=None):
        self.value_label.setText(str(value))
        if color:
            self.value_label.setStyleSheet(
                "color:%s; font-size:14px; font-weight:bold; background:transparent;" % color)


class DotLeader(QWidget):
    """Top-5 行中的点状引导线。"""

    def __init__(self, parent=None):
        super(DotLeader, self).__init__(parent)
        self.setMinimumWidth(12)
        self.setFixedHeight(12)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#334155"))
        y = self.height() / 2.0
        x = 2.0
        while x < self.width() - 2:
            p.drawEllipse(QPointF(x, y), 1.0, 1.0)
            x += 7.0
        p.end()


class ProbBar(QWidget):
    """圆角概率条。"""

    def __init__(self, height=6, parent=None):
        super(ProbBar, self).__init__(parent)
        self._value = 0.0
        self._color = QColor(theme.ACCENT)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_value(self, value, color=None):
        try:
            self._value = max(0.0, min(1.0, float(value)))
        except Exception:
            self._value = 0.0
        if color:
            self._color = QColor(color)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height())
        radius = self.height() / 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0C1422"))
        p.drawRoundedRect(rect, radius, radius)
        if self._value > 0:
            width = max(self.height(), rect.width() * self._value)
            fill = QRectF(0, 0, min(width, rect.width()), rect.height())
            grad = QLinearGradient(0, 0, fill.width(), 0)
            grad.setColorAt(0.0, self._color.darker(118))
            grad.setColorAt(1.0, self._color.lighter(112))
            p.setBrush(grad)
            p.drawRoundedRect(fill, radius, radius)
        p.end()


class ProbRow(QFrame):
    """一行 Top-5 概率：类别名 + 百分比 + 进度条。"""

    def __init__(self, rank=1, parent=None):
        super(ProbRow, self).__init__(parent)
        self.setObjectName("probRow")
        self.setProperty("highlight", False)
        self.setFixedHeight(42)
        v = QVBoxLayout(self)
        v.setContentsMargins(9, 4, 9, 5)
        v.setSpacing(2)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        self.rank_label = QLabel("%02d" % rank)
        self.rank_label.setFixedWidth(20)
        self.rank_label.setStyleSheet(
            "color:%s; font-size:10px; font-weight:bold; background:transparent;"
            % theme.FAINT)
        self.name_label = ElidedLabel("--")
        self.name_label.setStyleSheet(
            "color:%s; font-size:13px; background:transparent;" % theme.TEXT)
        self.pct_label = QLabel("--")
        self.pct_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.pct_label.setFixedWidth(56)
        self.pct_label.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold; font-family:'Consolas';"
            " background:transparent;" % theme.MUTED)
        row.addWidget(self.rank_label)
        row.addWidget(self.name_label, 3)
        row.addWidget(DotLeader(), 2)
        row.addWidget(self.pct_label)
        v.addLayout(row)
        self.bar = ProbBar()
        v.addWidget(self.bar)
        self._rank = rank

    def set_data(self, name, prob, highlight=False):
        try:
            prob = float(prob)
        except Exception:
            prob = 0.0
        color = theme.prob_color(prob)
        self.name_label.setText(name)
        self.pct_label.setText("%.1f%%" % (prob * 100.0))
        self.pct_label.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold; font-family:'Consolas';"
            " background:transparent;" % color)
        self.name_label.setStyleSheet(
            "color:%s; font-size:13px; font-weight:%s; background:transparent;"
            % (theme.TITLE if highlight else theme.TEXT,
               "bold" if highlight else "normal"))
        self.rank_label.setStyleSheet(
            "color:%s; font-size:10px; font-weight:bold; background:transparent;"
            % (color if highlight else theme.FAINT))
        self.bar.set_value(prob, color)
        self.setProperty("highlight", bool(highlight))
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_rank(self, rank):
        self._rank = rank
        self.rank_label.setText("%02d" % rank)


class Spinner(QWidget):
    """旋转忙碌指示器。"""

    def __init__(self, diameter=28, color=None, parent=None):
        super(Spinner, self).__init__(parent)
        self._angle = 0
        self._color = QColor(color or theme.ACCENT)
        self.setFixedSize(diameter, diameter)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)

    def start(self):
        if not self._timer.isActive():
            self._timer.start()

    def stop(self):
        self._timer.stop()

    def is_spinning(self):
        return self._timer.isActive()

    def _tick(self):
        self._angle = (self._angle + 24) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(3, 3, self.width() - 6, self.height() - 6)
        track = QColor(self._color)
        track.setAlpha(45)
        p.setPen(QPen(track, 3.0, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(rect)
        p.setPen(QPen(self._color, 3.0, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, int((90 - self._angle) * 16), int(-110 * 16))
        p.end()


class ImageDropArea(QWidget):
    """单张识别页的图像预览区：拖拽 / 点击 / 粘贴由页面负责接入。"""

    fileDropped = pyqtSignal(str)
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super(ImageDropArea, self).__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(320, 320)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._pixmap = QPixmap()
        self._scaled = QPixmap()
        self._drag_active = False
        self._hover = False
        self._busy = False
        self._angle = 0
        self._busy_title = "识别中…"
        self._busy_hint = "正在提取视觉与文本特征"
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)

    # ---------------- 数据 ----------------
    def set_pixmap(self, pixmap):
        self._pixmap = pixmap if pixmap is not None else QPixmap()
        self._rescale()
        self.update()

    def clear(self):
        self._pixmap = QPixmap()
        self._scaled = QPixmap()
        self.update()

    def has_image(self):
        return not self._pixmap.isNull()

    def set_busy(self, busy, title="识别中…", hint="正在提取视觉与文本特征"):
        self._busy = bool(busy)
        self._busy_title = title
        self._busy_hint = hint
        if busy:
            self._timer.start()
        else:
            self._timer.stop()
        self.setCursor(Qt.ArrowCursor if busy else Qt.PointingHandCursor)
        self.update()

    def _tick(self):
        self._angle = (self._angle + 18) % 360
        self.update()

    def _rescale(self):
        if self._pixmap.isNull():
            self._scaled = QPixmap()
            return
        target = self.rect().adjusted(20, 20, -20, -20).size()
        if target.width() <= 10 or target.height() <= 10:
            self._scaled = self._pixmap
            return
        self._scaled = self._pixmap.scaled(target, Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation)

    # ---------------- 事件 ----------------
    def resizeEvent(self, event):
        super(ImageDropArea, self).resizeEvent(event)
        self._rescale()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super(ImageDropArea, self).enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super(ImageDropArea, self).leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and not self._busy:
            self.clicked.emit()
        super(ImageDropArea, self).mouseReleaseEvent(event)

    def _mime_has_image(self, mime):
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if path.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):
                    return path
        return None

    def dragEnterEvent(self, event):
        path = self._mime_has_image(event.mimeData())
        if path:
            self._drag_active = True
            event.acceptProposedAction()
            self.update()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._drag_active = False
        self.update()
        super(ImageDropArea, self).dragLeaveEvent(event)

    def dropEvent(self, event):
        self._drag_active = False
        path = self._mime_has_image(event.mimeData())
        if path:
            event.acceptProposedAction()
            self.fileDropped.emit(path)
        self.update()

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = 13.0
        path = rounded_path(rect, radius)

        if self.has_image():
            p.fillPath(path, QColor("#0A1220"))
            p.save()
            p.setClipPath(path)
            if not self._scaled.isNull():
                x = rect.x() + (rect.width() - self._scaled.width()) / 2.0
                y = rect.y() + (rect.height() - self._scaled.height()) / 2.0
                p.drawPixmap(QPointF(x, y), self._scaled)
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(45, 212, 191, 70), 1.2))
            p.drawPath(path)
            # 角标
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(11, 18, 32, 190))
            chip = QRectF(rect.left() + 12, rect.top() + 12, 58, 24)
            p.drawRoundedRect(chip, 7, 7)
            p.setPen(QColor(45, 212, 191))
            font = theme.make_font(10, bold=True)
            p.setFont(font)
            p.drawText(chip, Qt.AlignCenter, "H&E 图像")
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            grad.setColorAt(0.0, QColor("#111C2F"))
            grad.setColorAt(1.0, QColor("#0B1422"))
            p.fillPath(path, grad)
            border = QColor(45, 212, 191, 150 if (self._drag_active or self._hover) else 95)
            pen = QPen(border, 1.6, Qt.SolidLine if self._drag_active else Qt.DashLine)
            pen.setDashPattern([6, 5])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

            cw, ch = rect.width(), rect.height()
            cx = rect.center().x()
            cy = rect.center().y()
            icon_size = 26.0
            icon_center = QPointF(cx, cy - 78)
            p.setPen(Qt.NoPen)
            icon_bg = QColor(45, 212, 191, 22 if not self._drag_active else 38)
            p.setBrush(icon_bg)
            p.drawEllipse(icon_center, 42, 42)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(45, 212, 191, 80), 1.0))
            p.drawEllipse(icon_center, 42, 42)
            draw_scan_glyph(p, icon_center, 42, QColor(theme.ACCENT))

            title = "松开鼠标，载入切片" if self._drag_active else \
                "拖拽切片照片到此处，或点击选择文件"
            p.setPen(QColor(theme.TITLE if self._drag_active else theme.TEXT))
            p.setFont(theme.make_font(14, bold=True))
            p.drawText(QRectF(rect.left() + 20, cy - 26, cw - 40, 30),
                       Qt.AlignHCenter | Qt.AlignVCenter, title)
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.make_font(11.5))
            p.drawText(QRectF(rect.left() + 20, cy + 8, cw - 40, 24),
                       Qt.AlignHCenter | Qt.AlignVCenter,
                       "支持 JPG / PNG · 也可直接按 Ctrl+V 粘贴")
            p.setPen(QColor(theme.FAINT))
            p.setFont(theme.make_font(10.5))
            p.drawText(QRectF(rect.left() + 20, cy + 36, cw - 40, 22),
                       Qt.AlignHCenter | Qt.AlignVCenter,
                       "建议使用清晰的 H&E 染色镜下照片")

        if self._busy:
            p.fillPath(path, QColor(9, 15, 27, 195))
            p.setPen(QPen(QColor(45, 212, 191, 45), 3.0, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            spinner_rect = QRectF(rect.center().x() - 20, rect.center().y() - 54, 40, 40)
            p.drawEllipse(spinner_rect)
            p.setPen(QPen(QColor(theme.ACCENT), 3.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(spinner_rect, int((90 - self._angle) * 16), int(-110 * 16))
            p.setPen(QColor(theme.TITLE))
            p.setFont(theme.make_font(15, bold=True))
            p.drawText(QRectF(rect.left(), rect.center().y() + 4, rect.width(), 28),
                       Qt.AlignCenter, self._busy_title)
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.make_font(11))
            p.drawText(QRectF(rect.left(), rect.center().y() + 34, rect.width(), 24),
                       Qt.AlignCenter, self._busy_hint)
        p.end()


# ==========================================================================
# 图鉴
# ==========================================================================
class ThumbWidget(QWidget):
    """图鉴卡片代表图（无图片时绘制系统色渐变占位块）。"""

    def __init__(self, class_id="", name="", system="", parent=None):
        super(ThumbWidget, self).__init__(parent)
        self.setFixedHeight(112)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.class_id = class_id
        self.name = name
        self.system = system
        self._pixmap = QPixmap()
        self._seed = sum((i + 1) * ord(c) for i, c in enumerate(class_id + system))

    def set_pixmap(self, pixmap):
        self._pixmap = pixmap if pixmap is not None else QPixmap()
        self.update()

    def has_pixmap(self):
        return not self._pixmap.isNull()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 9.0
        path = rounded_path(rect, radius)
        if self.has_pixmap():
            p.fillPath(path, QColor("#0A1220"))
            p.save()
            p.setClipPath(path)
            scaled = self._pixmap.scaled(rect.size().toSize(),
                                         Qt.KeepAspectRatioByExpanding,
                                         Qt.SmoothTransformation)
            x = rect.x() + (rect.width() - scaled.width()) / 2.0
            y = rect.y() + (rect.height() - scaled.height()) / 2.0
            p.drawPixmap(QPointF(x, y), scaled)
            p.restore()
            p.setPen(QPen(QColor(255, 255, 255, 14), 1))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        else:
            color = QColor(theme.system_color(self.system))
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 68))
            grad.setColorAt(0.55, QColor(23, 32, 49, 235))
            grad.setColorAt(1.0, QColor(11, 18, 32, 255))
            p.fillPath(path, grad)
            # 细胞装饰
            rng = self._seed
            for i in range(4):
                rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
                cx = rect.left() + 18 + (rng % max(1, int(rect.width() - 36)))
                rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
                cy = rect.top() + 16 + (rng % max(1, int(rect.height() - 32)))
                r = 7 + (rng % 16)
                cell = QColor(color.red(), color.green(), color.blue(), 22)
                p.setBrush(cell)
                p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 36), 1))
                p.drawEllipse(QPointF(cx, cy), r, r * 0.82)
                p.setBrush(QColor(color.red(), color.green(), color.blue(), 55))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(cx, cy), max(2.0, r * 0.22),
                               max(2.0, r * 0.22))
            p.setPen(Qt.NoPen)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 20), 1))
            p.drawPath(path)
            # 大号首字
            p.setPen(QColor(255, 255, 255, 38))
            p.setFont(theme.make_font(42, bold=True))
            p.drawText(rect, Qt.AlignCenter, (self.name or "?")[:1])
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.make_font(9.5))
            p.drawText(rect.adjusted(10, 0, -10, -7),
                       Qt.AlignLeft | Qt.AlignBottom, "暂无代表图")
        p.end()


class GalleryCard(QFrame):
    """图鉴网格卡片，点击查看知识卡。"""

    clicked = pyqtSignal(str)

    def __init__(self, cls, parent=None):
        super(GalleryCard, self).__init__(parent)
        self.setObjectName("galleryCard")
        self.setProperty("hover", False)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(198)
        self.setMinimumWidth(190)
        self.class_id = cls.get("id", "")
        self._cls = cls
        v = QVBoxLayout(self)
        v.setContentsMargins(9, 9, 9, 10)
        v.setSpacing(8)
        self.thumb = ThumbWidget(self.class_id, cls.get("name", ""),
                                 cls.get("system", ""))
        self.thumb.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.name_label = QLabel(cls.get("name", ""))
        self.name_label.setWordWrap(True)
        self.name_label.setFixedHeight(34)
        self.name_label.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold; background:transparent;"
            % theme.TITLE)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(4)
        self.tag = Tag(cls.get("system", ""), theme.system_color(cls.get("system", "")), 10)
        self.hint = QLabel("查看 ›")
        self.hint.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        bottom.addWidget(self.tag)
        bottom.addStretch(1)
        bottom.addWidget(self.hint)
        v.addWidget(self.thumb)
        v.addWidget(self.name_label)
        v.addLayout(bottom)
        for child in (self.name_label, self.tag, self.hint):
            child.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_thumb(self, pixmap):
        self.thumb.set_pixmap(pixmap)

    def enterEvent(self, event):
        self.setProperty("hover", True)
        theme.repolish(self)
        self.hint.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.ACCENT)
        super(GalleryCard, self).enterEvent(event)

    def leaveEvent(self, event):
        self.setProperty("hover", False)
        theme.repolish(self)
        self.hint.setStyleSheet(
            "color:%s; font-size:10px; background:transparent;" % theme.FAINT)
        super(GalleryCard, self).leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.class_id)
        super(GalleryCard, self).mouseReleaseEvent(event)


# ==========================================================================
# 模型架构图
# ==========================================================================
class ArchDiagram(QWidget):
    """关于页的模型架构示意图（纯 QPainter 绘制）。"""

    BOX_W = 880.0
    BOX_H = 152.0

    def __init__(self, alpha=0.55, beta=0.45, parent=None):
        super(ArchDiagram, self).__init__(parent)
        self.alpha = alpha
        self.beta = beta
        self.setMinimumHeight(168)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.BOX_W
        h = self.BOX_H
        scale = min(self.width() / w, self.height() / h)
        p.translate((self.width() - w * scale) / 2.0,
                    (self.height() - h * scale) / 2.0)
        p.scale(scale, scale)

        def box(x, y, bw, bh, title, sub, color):
            rect = QRectF(x, y, bw, bh)
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 110), 1.1))
            p.setBrush(QColor(19, 28, 46))
            p.drawRoundedRect(rect, 7, 7)
            p.setPen(QColor(color))
            p.setFont(theme.make_font(10.5, bold=True))
            p.drawText(QRectF(x + 8, y + 7, bw - 16, 16),
                       Qt.AlignHCenter | Qt.AlignVCenter, title)
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.make_font(8.6))
            p.drawText(QRectF(x + 6, y + 23, bw - 12, bh - 26),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, sub)

        # 两路输入 / 双塔
        box(0, 88, 128, 46, "切片图像", "H&E · 224×224", QColor(theme.ACCENT))
        box(0, 16, 128, 46, "中文语义", "26 类知识卡提示词", QColor(theme.SKY))
        box(154, 88, 140, 46, "图像塔", "Chinese-CLIP ViT-B/16", QColor(theme.ACCENT))
        box(154, 16, 140, 46, "文本塔", "中文 CLIP 文本编码器", QColor(theme.SKY))
        box(320, 88, 112, 46, "视觉特征", "512-d embedding", QColor(theme.ACCENT))
        box(320, 16, 112, 46, "语义锚点", "512-d embedding", QColor(theme.SKY))
        box(470, 42, 174, 82, "晚期融合 + 分类头", "α·视觉 + β·文字  (α=%.2f, β=%.2f)"
            % (self.alpha, self.beta), QColor(theme.WARN))
        box(676, 42, 156, 82, "Top-5 概率", "ONNX Runtime · CPU 推理",
            QColor(theme.ACCENT_LIGHT))

        accent = QColor(theme.MUTED)
        draw_arrow(p, QPointF(128, 111), QPointF(152, 111), accent)
        draw_arrow(p, QPointF(128, 39), QPointF(152, 39), accent)
        draw_arrow(p, QPointF(294, 111), QPointF(318, 111), accent)
        draw_arrow(p, QPointF(294, 39), QPointF(318, 39), accent)
        draw_arrow(p, QPointF(432, 111), QPointF(468, 96), accent)
        draw_arrow(p, QPointF(432, 39), QPointF(468, 56), accent)
        draw_arrow(p, QPointF(644, 83), QPointF(674, 83), accent)
        p.end()
