# -*- coding: utf-8 -*-
"""深色医学主题：颜色常量、字体与全局 QSS。

设计语言
--------
* 背景 #0F172A / 侧栏 #0B1220 / 卡片 #1B2333 / 描边 #253044
* 主强调 #2DD4BF（青绿）· 次强调 #38BDF8（天蓝）
* 警示 #FBBF24 · 危险 #F87171 · 正文 #E5E7EB · 弱化 #94A3B8
* 圆角 10–14px，卡片内边距 16–20px
"""
from PyQt5.QtGui import QColor, QFont

# --------------------------------------------------------------------------
# 颜色
# --------------------------------------------------------------------------
BG = "#0F172A"
SIDEBAR = "#0B1220"
CARD = "#1B2333"
CARD_HOVER = "#1E2A3D"
BORDER = "#253044"
BORDER_SOFT = "#202B3E"
INPUT = "#141E30"
SEL_BG = "#16233A"

ACCENT = "#2DD4BF"
ACCENT_DARK = "#14B8A6"
ACCENT_LIGHT = "#5EEAD4"
SKY = "#38BDF8"
WARN = "#FBBF24"
DANGER = "#F87171"
GREEN = "#34D399"
VIOLET = "#A78BFA"
PINK = "#F472B6"

TEXT = "#E5E7EB"
MUTED = "#94A3B8"
TITLE = "#F8FAFC"
FAINT = "#64748B"

FONT_FAMILY = "Microsoft YaHei UI"
MONO_FAMILY = "Consolas"

# 11 个系统的标签颜色
SYSTEM_COLORS = {
    "循环障碍": "#38BDF8",
    "代谢与肝脏": "#FBBF24",
    "心血管": "#F87171",
    "炎症": "#FB923C",
    "修复": "#34D399",
    "传染病": "#A78BFA",
    "肿瘤": "#F472B6",
    "消化": "#2DD4BF",
    "呼吸": "#60A5FA",
    "泌尿": "#22D3EE",
    "内分泌与生殖": "#C084FC",
}


def system_color(system):
    """系统名 -> 强调色。"""
    return SYSTEM_COLORS.get(system or "", MUTED)


def prob_color(prob):
    """置信度色阶：>=0.7 青绿；0.4–0.7 琥珀；<0.4 红。"""
    try:
        p = float(prob)
    except Exception:
        return MUTED
    if p >= 0.7:
        return ACCENT
    if p >= 0.4:
        return WARN
    return DANGER


def qcolor(value, alpha=None):
    """QColor 便捷构造（alpha 0-255）。"""
    c = QColor(value)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def rgba(hex_color, alpha_percent):
    """'#2DD4BF' + 12 -> 'rgba(45,212,191,12%)'（用于 QSS）。"""
    c = QColor(hex_color)
    return "rgba(%d,%d,%d,%s%%)" % (c.red(), c.green(), c.blue(), alpha_percent)


def make_font(size=13, bold=False, family=FONT_FAMILY, weight=None):
    """按逻辑像素创建字体。"""
    f = QFont(family)
    f.setPixelSize(int(size))
    if weight is not None:
        f.setWeight(int(weight))
    elif bold:
        f.setWeight(QFont.Bold)
    else:
        f.setWeight(QFont.Normal)
    f.setStyleStrategy(QFont.PreferAntialias)
    return f


def tag_style(color, size=11, alpha=13, border_alpha=38, padding="3px 9px"):
    """胶囊标签的内联样式。"""
    return (
        "QLabel { color: %s; background-color: %s; border: 1px solid %s;"
        " border-radius: 9px; padding: %s; font-size: %dpx; font-weight: bold; }"
        % (color, rgba(color, alpha), rgba(color, border_alpha), padding, size)
    )


def repolish(widget):
    """动态属性变化后刷新 QSS。"""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


# --------------------------------------------------------------------------
# 全局 QSS（$NAME 占位符由 stylesheet() 替换）
# --------------------------------------------------------------------------
_QSS = r"""
* { outline: 0; }
QWidget {
    color: $TEXT;
    font-family: "Microsoft YaHei UI";
    font-size: 13px;
}
QMainWindow, QDialog { background-color: $BG; }
QWidget#content, QWidget#pageRoot { background-color: $BG; }
QStackedWidget#innerStack { background-color: transparent; }
QWidget#transparentPage { background-color: transparent; }
QWidget#sidebar { background-color: $SIDEBAR; border-right: 1px solid $BORDER; }

/* ---------------- 卡片 ---------------- */
QFrame#card {
    background-color: $CARD;
    border: 1px solid $BORDER;
    border-radius: 14px;
}
QFrame#subCard {
    background-color: $INPUT;
    border: 1px solid $BORDER_SOFT;
    border-radius: 10px;
}
QFrame#knowledgeCard {
    background-color: $INPUT;
    border: 1px solid #22314A;
    border-radius: 12px;
}
QFrame#modelCard {
    background-color: #101A2B;
    border: 1px solid $BORDER;
    border-radius: 12px;
}
QFrame#statCard {
    background-color: $INPUT;
    border: 1px solid $BORDER;
    border-radius: 12px;
}
QFrame#warnBox {
    background-color: $WARN_BG;
    border: 1px solid $WARN_BORDER;
    border-radius: 9px;
}
QFrame#errorBox {
    background-color: $DANGER_BG;
    border: 1px solid $DANGER_BORDER;
    border-radius: 10px;
}
QFrame#galleryCard {
    background-color: $CARD;
    border: 1px solid $BORDER;
    border-radius: 12px;
}
QFrame#galleryCard[hover="true"] {
    background-color: $CARD_HOVER;
    border: 1px solid $ACCENT;
}
QFrame#probRow {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
}
QFrame#probRow[highlight="true"] {
    background-color: $ACCENT_BG;
    border: 1px solid $ACCENT_BORDER;
}

/* ---------------- 文字 ---------------- */
QLabel { background-color: transparent; }
QLabel#pageTitle { color: $TITLE; font-size: 24px; font-weight: bold; }
QLabel#pageSubtitle { color: $MUTED; font-size: 12px; }
QLabel#cardTitle { color: $TITLE; font-size: 15px; font-weight: bold; }
QLabel#sectionLabel { color: $MUTED; font-size: 11px; font-weight: bold; }
QLabel#muted { color: $MUTED; font-size: 12px; }
QLabel#tiny { color: $FAINT; font-size: 11px; }
QLabel#nameBig { color: $TITLE; font-size: 28px; font-weight: bold; }
QLabel#confBig { font-size: 34px; font-weight: bold; }
QLabel#appTitle { color: $TITLE; font-size: 15px; font-weight: bold; }
QLabel#appSubtitle { color: $FAINT; font-size: 9px; letter-spacing: 1px; }
QLabel#navSection { color: #5C6B82; font-size: 10px; font-weight: bold; letter-spacing: 1px; }
QLabel#dialogTitle { color: $TITLE; font-size: 24px; font-weight: bold; }
QLabel#bigStat { color: $ACCENT; font-size: 26px; font-weight: bold; }

/* ---------------- 按钮 ---------------- */
QPushButton {
    background-color: $INPUT;
    color: $TEXT;
    border: 1px solid $BORDER;
    border-radius: 9px;
    padding: 8px 14px;
    font-size: 13px;
}
QPushButton:hover {
    background-color: #1B2940;
    border-color: #334155;
    color: $TITLE;
}
QPushButton:pressed { background-color: #0F1727; }
QPushButton:disabled {
    color: #5A6A81;
    background-color: #121A29;
    border-color: #1E293B;
}
QPushButton#primary {
    background-color: $ACCENT;
    color: #042F2A;
    border: 1px solid $ACCENT;
    font-weight: bold;
}
QPushButton#primary:hover { background-color: $ACCENT_LIGHT; border-color: $ACCENT_LIGHT; }
QPushButton#primary:pressed { background-color: $ACCENT_DARK; }
QPushButton#primary:disabled {
    background-color: #134E4A;
    color: #6F9A95;
    border-color: #134E4A;
}
QPushButton#sky {
    color: $SKY;
    border: 1px solid $SKY_BORDER;
    background-color: $SKY_BG;
}
QPushButton#sky:hover { background-color: $SKY_HOVER; border-color: $SKY; color: #7DD3FC; }
QPushButton#danger {
    color: $DANGER;
    border: 1px solid $DANGER_BORDER;
    background-color: $DANGER_BG;
}
QPushButton#danger:hover { background-color: $DANGER_HOVER; border-color: $DANGER; }
QPushButton#ghost {
    background-color: transparent;
    border: 1px solid transparent;
    color: $MUTED;
    padding: 5px 8px;
}
QPushButton#ghost:hover { color: $ACCENT; background-color: $ACCENT_BG; }
QPushButton#small {
    padding: 5px 10px;
    font-size: 12px;
    border-radius: 8px;
}
QPushButton#navButton {
    background-color: transparent;
    border: none;
    border-radius: 9px;
    color: $MUTED;
    text-align: left;
    padding-left: 46px;
    font-size: 14px;
}
QPushButton#navButton:hover { background-color: #121E30; color: $TEXT; }
QPushButton#navButton:checked {
    background-color: $SEL_BG;
    color: $ACCENT;
    font-weight: bold;
}

/* ---------------- 输入框 / 下拉 ---------------- */
QLineEdit {
    background-color: $INPUT;
    border: 1px solid $BORDER;
    border-radius: 9px;
    padding: 8px 12px;
    color: $TEXT;
    selection-background-color: $ACCENT;
    selection-color: #042F2A;
    font-size: 13px;
}
QLineEdit:hover { border-color: #334155; }
QLineEdit:focus { border: 1px solid $ACCENT; }
QLineEdit::placeholder { color: $FAINT; }
QComboBox {
    background-color: $INPUT;
    border: 1px solid $BORDER;
    border-radius: 9px;
    padding: 8px 32px 8px 12px;
    color: $TEXT;
    font-size: 13px;
}
QComboBox:hover { border-color: #334155; }
QComboBox:focus { border-color: $ACCENT; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: none; width: 0; height: 0; }
QComboBox QAbstractItemView {
    background-color: #151F31;
    border: 1px solid $BORDER;
    border-radius: 8px;
    padding: 4px;
    color: $TEXT;
    outline: 0;
    selection-background-color: $SEL_BG;
    selection-color: $ACCENT;
}
QComboBox QAbstractItemView::item { min-height: 30px; padding-left: 8px; border-radius: 5px; }

/* ---------------- 表格 ---------------- */
QTableWidget {
    background-color: transparent;
    alternate-background-color: #182131;
    border: none;
    gridline-color: transparent;
    selection-background-color: $SEL_BG;
    selection-color: $TITLE;
    font-size: 12px;
}
QTableWidget::item {
    padding-left: 10px;
    padding-right: 10px;
    border-bottom: 1px solid #1E293B;
}
QTableWidget::item:selected { background-color: $SEL_BG; }
QHeaderView { background-color: transparent; }
QHeaderView::section {
    background-color: #131C2E;
    color: $MUTED;
    font-size: 11px;
    font-weight: bold;
    padding: 10px;
    border: none;
    border-bottom: 1px solid $BORDER;
}
QTableCornerButton::section { background-color: #131C2E; border: none; }

/* ---------------- 进度条 ---------------- */
QProgressBar {
    background-color: #0D1526;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                      stop:0 $ACCENT_DARK, stop:1 $ACCENT);
    border-radius: 4px;
}
QProgressBar#amber::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                      stop:0 #D97706, stop:1 $WARN);
}

/* ---------------- 滚动条 ---------------- */
QScrollArea { background-color: transparent; border: none; }
QScrollArea > QWidget > QWidget { background-color: transparent; }
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 1px 2px 1px;
}
QScrollBar::handle:vertical {
    background: #2A3650;
    min-height: 30px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover { background: #3C4B67; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 1px 2px 1px 2px;
}
QScrollBar::handle:horizontal {
    background: #2A3650;
    min-width: 30px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal:hover { background: #3C4B67; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

/* ---------------- 状态栏 / 提示 ---------------- */
QStatusBar {
    background-color: $SIDEBAR;
    border-top: 1px solid $BORDER;
    color: $MUTED;
    font-size: 11px;
}
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $MUTED; font-size: 11px; }
QToolTip {
    background-color: #1B2639;
    color: $TEXT;
    border: 1px solid #334155;
    padding: 6px 8px;
    font-size: 12px;
}
QMessageBox { background-color: $BG; }
QMessageBox QLabel { color: $TEXT; font-size: 13px; }
QMenu {
    background-color: #151F31;
    border: 1px solid $BORDER;
    color: $TEXT;
    padding: 4px;
}
QMenu::item { padding: 6px 22px; border-radius: 5px; }
QMenu::item:selected { background-color: $SEL_BG; color: $ACCENT; }
QDialogButtonBox QPushButton { min-width: 78px; }
"""


def stylesheet():
    """展开占位符后的全局 QSS。"""
    colors = {
        "BG": BG,
        "SIDEBAR": SIDEBAR,
        "CARD": CARD,
        "CARD_HOVER": CARD_HOVER,
        "BORDER": BORDER,
        "BORDER_SOFT": BORDER_SOFT,
        "INPUT": INPUT,
        "SEL_BG": SEL_BG,
        "ACCENT": ACCENT,
        "ACCENT_DARK": ACCENT_DARK,
        "ACCENT_LIGHT": ACCENT_LIGHT,
        "SKY": SKY,
        "WARN": WARN,
        "DANGER": DANGER,
        "TEXT": TEXT,
        "MUTED": MUTED,
        "TITLE": TITLE,
        "FAINT": FAINT,
        "ACCENT_BG": rgba(ACCENT, 8),
        "ACCENT_BORDER": rgba(ACCENT, 30),
        "WARN_BG": rgba(WARN, 10),
        "WARN_BORDER": rgba(WARN, 35),
        "DANGER_BG": rgba(DANGER, 9),
        "DANGER_BORDER": rgba(DANGER, 35),
        "DANGER_HOVER": rgba(DANGER, 15),
        "SKY_BG": rgba(SKY, 8),
        "SKY_BORDER": rgba(SKY, 38),
        "SKY_HOVER": rgba(SKY, 14),
    }
    css = _QSS
    # 先替换长键，避免 $ACCENT 吃掉 $ACCENT_LIGHT
    for key in sorted(colors, key=len, reverse=True):
        css = css.replace("$" + key, colors[key])
    return css


def apply_theme(app):
    """给 QApplication 应用主题。"""
    app.setStyle("Fusion")
    app.setFont(make_font(13))
    app.setStyleSheet(stylesheet())
