"""Session-only image study pages for the offline, model-free edition."""
import os
import random
from pathlib import Path

from PIL import Image, ImageOps
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPixmap
from PyQt5.QtWidgets import (QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
                             QSizePolicy, QWidget)

from study_app import Viewer, button, label, panel, layout, row, TEXT, TEAL, DIM, AMBER


_SUFFIXES = ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tif', '.tiff')
_CHOOSER = '图片文件 (' + ' '.join('*' + s for s in _SUFFIXES) + ')'
_FORMATS = 'JPEG、PNG、BMP、WebP、TIFF'
_CONTROLS = '滚轮缩放  ·  拖动平移  ·  双击复位'


def _files(paths, folders=True):
    """Expand local folders in a stable order. Never follow directory links."""
    for item in paths:
        if not item:
            continue
        try:
            p = Path(item)
            if p.is_dir() and folders:
                for base, dirs, names in os.walk(str(p), followlinks=False):
                    dirs.sort(key=str.casefold)
                    for name in sorted(names, key=str.casefold):
                        if name.lower().endswith(_SUFFIXES):
                            yield Path(base) / name
            elif p.suffix.lower() in _SUFFIXES and p.is_file():
                yield p
        except (OSError, ValueError, RuntimeError):
            continue


def _urls(event):
    return [u.toLocalFile() for u in event.mimeData().urls()
            if u.isLocalFile() and not u.host() and u.toLocalFile()]


class _Drops:
    """Accept only local file URLs. A drop never moves the source file."""
    def dragEnterEvent(self, event):
        if _urls(event) and event.possibleActions() & Qt.CopyAction:
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        files = _urls(event)
        if files and event.possibleActions() & Qt.CopyAction:
            self.accept_files(files)
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()


class _Canvas(_Drops, Viewer):
    def __init__(self, choose, accept_files):
        super().__init__()
        self.choose = choose
        self.accept_files = accept_files
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.message = '点击打开图片，或将图片拖到这里'
        self.detail = _FORMATS

    def empty(self, message, detail=_FORMATS):
        self.message, self.detail = message, detail
        self.put(None)
        self.viewport().setCursor(Qt.PointingHandCursor)
        self.viewport().update()

    def display(self, path):
        # Decode only the selected frame. Keeping just one pixmap per viewer
        # avoids exhausting RAM when an album contains hundreds of photos.
        try:
            with Image.open(path, formats=('JPEG', 'PNG', 'TIFF', 'BMP', 'WEBP')) as src:
                if Image.MAX_IMAGE_PIXELS and src.width * src.height > Image.MAX_IMAGE_PIXELS:
                    self.empty('图片过大，请改用导出的局部图', '点击选择其他图片')
                    return ''
                im = ImageOps.exif_transpose(src)
                dimensions = '%d × %d' % im.size
                if 'A' in im.getbands() or 'transparency' in im.info:
                    rgba = im.convert('RGBA')
                    im = Image.new('RGB', rgba.size, 'white')
                    im.paste(rgba, mask=rgba.getchannel('A'))
                else:
                    im = im.convert('RGB')
                pixels = im.tobytes()
                qimage = QImage(pixels, im.width, im.height, im.width * 3,
                                QImage.Format_RGB888)
                pix = QPixmap.fromImage(qimage)
                if pix.isNull():
                    raise ValueError('empty image')
        except (OSError, ValueError, SyntaxError, RuntimeError, MemoryError, OverflowError,
                Image.DecompressionBombError):
            self.empty('图片无法读取', '文件可能已移动或损坏，点击重新选择')
            return ''
        self.put(pix)
        self.viewport().setCursor(Qt.OpenHandCursor)
        return dimensions

    def mousePressEvent(self, event):
        if not self.pic and event.button() == Qt.LeftButton:
            event.accept()
            self.choose()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.pic:
            return
        painter = QPainter(self.viewport())
        bounds = self.viewport().rect()
        font = painter.font()
        for offset, size, text, color in (
                (-43, 29, '＋', '#aab7ff'),
                (0, 16, self.message, '#f0f2ff'),
                (32, 13, self.detail, '#aebade')):
            font.setPixelSize(size)
            painter.setFont(font)
            painter.setPen(QColor(color))
            painter.drawText(bounds.translated(0, offset), Qt.AlignCenter, text)
        painter.end()


def _caption():
    # An unusually long filename must never change the window minimum width.
    w = label('', 17, TEXT, True)
    w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.setMinimumWidth(40)
    return w


def _horizontal(parent):
    h = QHBoxLayout(parent)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(14)
    return h


class LocalAlbum(_Drops, QWidget):
    """Two independent instances keep gross and micro files separate."""
    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.paths = []
        self._seen = set()
        self._visible = []
        self._testing = False
        self.blind = False
        self.setAcceptDrops(True)
        self.accept_files = self.add_paths
        h = _horizontal(self)
        left, v = panel(14, 10)
        left.setFixedWidth(276)
        h.addWidget(left)
        self.count = label('', 13, DIM)
        caption = {'gross': '大体标本', 'micro': '病理切片'}[kind]
        v.addLayout(row(label(caption, 19, TEXT, True), None, self.count))
        v.addLayout(row(button('选择图片', self._pick, 'primary'),
                        button('选择文件夹', self._folder)))
        self.search = QLineEdit()
        self.search.setPlaceholderText('按文件名筛选')
        self.search.setClearButtonEnabled(True)
        self.search.setAcceptDrops(False)
        v.addWidget(self.search)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.setUniformItemSizes(True)
        self.list.setAcceptDrops(False)
        v.addWidget(self.list, 1)
        self.reset_button = button('清空筛选', self.reset_filter)
        self.clear_button = button('清空列表', self.clear_album)
        self.clear_button.setToolTip('只清空本页列表，原图保留在磁盘上')
        v.addLayout(row(self.reset_button, self.clear_button))
        main, rv = panel(16, 11)
        h.addWidget(main, 1)
        self.position = label('', 14, TEAL, True)
        self.quiz = button('随机自测', self.random_test)
        self.reveal = button('遮住文件名', self.toggle, 'primary')
        rv.addLayout(row(self.position, None, self.quiz, self.reveal))
        self.title = _caption()
        self.prev = button('上一张', lambda: self.move(-1))
        self.next = button('下一张', lambda: self.move(1))
        title_row = row(self.title, self.prev, self.next)
        title_row.setStretch(0, 1)
        rv.addLayout(title_row)
        self.viewer = _Canvas(self._pick, self.add_paths)
        rv.addWidget(self.viewer, 1)
        self.meta = label('', 13, DIM)
        self.reset = button('复位', self.viewer.reset)
        rv.addLayout(row(self.meta, None, self.reset))
        self.search.textChanged.connect(self._filter)
        self.list.currentRowChanged.connect(self._show)
        self._refresh()

    def _pick(self):
        paths, _ = QFileDialog.getOpenFileNames(self, '选择本地图片', '', _CHOOSER)
        if paths:
            self.add_paths(paths)

    def _folder(self):
        path = QFileDialog.getExistingDirectory(self, '选择图片文件夹（含子文件夹）')
        if path:
            self.add_paths([path])

    def add_paths(self, paths):
        added = []
        for path in _files(paths):
            try:
                key = path.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            if key not in self._seen:
                self._seen.add(key)
                added.append(path)
        if not added:
            self.meta.setText('没有新增图片，请检查格式或是否已添加')
            return
        self.paths.extend(added)
        self._clear_query()
        self._refresh(random.choice(added) if self._testing else added[0])

    def clear_album(self):
        self.paths.clear()
        self._seen.clear()
        self.reset_filter()

    def _clear_query(self):
        self.search.blockSignals(True)
        self.search.setText('')
        self.search.blockSignals(False)

    def reset_filter(self):
        current = self._current()
        self._testing = False
        self._clear_query()
        self._refresh(current)

    def _filter(self, _):
        self._refresh(self._current())

    def _current(self):
        i = self.list.currentRow()
        return self._visible[i] if 0 <= i < len(self._visible) else None

    def _refresh(self, current=None):
        query = self.search.text().strip().casefold()
        self._visible = [p for p in self.paths if query in p.name.casefold()]
        testing = self._testing
        self.search.setVisible(not testing)
        self.reset_button.setText('结束自测' if testing else '清空筛选')
        self.clear_button.setEnabled(bool(self.paths))
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems(['图片 %03d' % (i+1) if testing else p.name
                            for i, p in enumerate(self._visible)])
        index = self._visible.index(current) if current in self._visible else 0
        self.list.setCurrentRow(index if self._visible else -1)
        self.list.blockSignals(False)
        self.count.setText(('%d / %d 张' % (len(self._visible), len(self.paths)))
                           if query else '%d 张' % len(self.paths))
        self._show(self.list.currentRow())

    def _show(self, i):
        n = len(self._visible)
        p = self._current()
        self.blind = self._testing
        self.prev.setEnabled(n > 1)
        self.next.setEnabled(n > 1)
        self.reveal.setEnabled(p is not None)
        self.position.setText(('自测' if self._testing else '浏览') +
                              ('   %d / %d' % (i+1, n) if n else ''))
        if p is None:
            if self._testing:
                msg = '先添加图片，再回忆每张图的病名'
            elif self.paths:
                msg = '未找到匹配图片，请清空筛选'
            else:
                msg = '点击打开图片，或拖入图片和文件夹'
            self.viewer.empty(msg)
            self.meta.setText('可添加多个文件，或选择包含图片的文件夹')
        else:
            size = self.viewer.display(p)
            self.meta.setText((size + '  ·  ' + _CONTROLS) if size else '可切换到其他图片')
        self.reset.setEnabled(bool(self.viewer.pic))
        self._answer()

    def _answer(self):
        p = self._current()
        shown = p is not None and not self.blind
        if shown:
            title = p.name
        elif self.blind:
            title = '想好答案后，查看文件名' if p else '自测以原图文件名为答案'
        else:
            title = '选择图片开始浏览' if not self.paths else '更换筛选词'
        self.title.setText(title)
        self.title.setToolTip(p.name if shown else '')
        self.reveal.setText('显示文件名' if self.blind else '遮住文件名')

    def toggle(self):
        if not self._current():
            return
        if not self._testing:
            p = self._current()
            self._testing = True
            self._clear_query()
            self._refresh(p)
        else:
            self.blind = not self.blind
            self._answer()

    def random_test(self):
        current = self._current()
        self._testing = True
        self._clear_query()
        choices = [p for p in self.paths if p != current] if len(self.paths) > 1 else self.paths
        self._refresh(random.choice(choices) if choices else None)

    def move(self, delta):
        if self._visible:
            self.list.setCurrentRow((self.list.currentRow() + delta) % len(self._visible))


class PhotoDesk(_Drops, QWidget):
    """One or two independent zoomable viewers. Opening two files fills both."""
    def __init__(self, double=False):
        super().__init__()
        self.double = double
        self.setAcceptDrops(True)
        self.viewers = []
        self.titles = []
        self.captions = []
        self.resets = []
        self.clears = []
        h = _horizontal(self)
        for i in range(2 if double else 1):
            box, v = panel(16, 12)
            h.addWidget(box, 1)
            name = ('左图' if i == 0 else '右图') if double else '单图浏览'
            pick = lambda checked=False, i=i: self._pick(i)
            viewer = _Canvas(pick, lambda paths, i=i: self.add_paths(paths, i))
            reset = button('复位', viewer.reset)
            clear = button('清空', lambda checked=False, i=i: self.clear(i))
            v.addLayout(row(label(name, 18, TEAL, True), None,
                            button('选择图片', pick, 'primary'), reset, clear))
            title = _caption()
            v.addWidget(title)
            v.addWidget(viewer, 1)
            caption = label('', 13, DIM)
            v.addWidget(caption)
            self.viewers.append(viewer)
            self.titles.append(title)
            self.captions.append(caption)
            self.resets.append(reset)
            self.clears.append(clear)
            self.clear(i)
        self.accept_files = self.add_paths

    def _pick(self, side):
        if self.double:
            paths, _ = QFileDialog.getOpenFileNames(self, '选择一张图片，或两张对照', '', _CHOOSER)
        else:
            name, _ = QFileDialog.getOpenFileName(self, '选择图片', '', _CHOOSER)
            paths = [name] if name else []
        if paths:
            self.add_paths(paths, side)

    def clear(self, side):
        self.viewers[side].empty('点击打开图片，或拖入本栏')
        self.titles[side].setText('可同时选择两张图片' if self.double else '选择本地图片开始浏览')
        self.titles[side].setToolTip('')
        self.captions[side].setText(_CONTROLS)
        self.resets[side].setEnabled(False)
        self.clears[side].setEnabled(False)

    def add_paths(self, paths, side=0):
        files = list(_files(paths, folders=False))
        if not files:
            self.captions[side].setText('请拖入本地图片文件')
            return
        pairs = enumerate(files[:2]) if self.double and len(files) > 1 else [(side, files[0])]
        for i, p in pairs:
            size = self.viewers[i].display(p)
            self.titles[i].setText(p.name)
            self.titles[i].setToolTip(p.name)
            self.captions[i].setText((size + '  ·  ' + _CONTROLS) if size else '请尝试其他图片')
            self.resets[i].setEnabled(bool(size))
            self.clears[i].setEnabled(True)


class Guide(QWidget):
    def __init__(self):
        super().__init__()
        body = layout(self, 0, 12)
        top, v = panel(21, 8)
        v.addWidget(label('本地读片指南', 22, TEXT, True))
        v.addWidget(label('免费版不含课程图片、教材或识别模型，不推断疾病。请使用自己有权查看的图片。', 15, DIM, False, True))
        body.addWidget(top)
        center = QHBoxLayout()
        center.setSpacing(14)
        for title, items in (
            ('相册与自测', [
                ('整理图片', '进入大体标本或病理切片，选择图片或文件夹。也可直接拖入，子文件夹中的图片会一并加入。'),
                ('回忆病名', '先把答案写在图片文件名中。点击随机自测，想好后显示文件名。切换图片时答案会重新隐藏。'),
                ('恢复浏览', '点击结束自测即可按文件名筛选。清空列表不会删除原图。')]),
            ('浏览与对照', [
                ('查看细节', '滚轮缩放，拖动平移。双击图片或点击复位，恢复完整视野。'),
                ('对照两图', '向左右两栏分别拖图，或一次选择两张。每栏可以独立缩放和复位。'),
                ('图片格式', '支持' + _FORMATS + '。多页图片只读首页，数字全切片请先导出普通图片。')])):
            card, v = panel(20, 8)
            v.addWidget(label(title, 18, TEAL, True))
            for key, text in items:
                v.addWidget(label(key, 15, TEXT, True))
                v.addWidget(label(text, 14, DIM, False, True))
            v.addStretch()
            center.addWidget(card, 1)
        body.addLayout(center, 1)
        bottom, v = panel(16, 6)
        v.addWidget(label('图片仅在本机内存中查看。应用不上传图片，不保存文件路径，退出后需重新添加。', 14, AMBER, True, True))
        body.addWidget(bottom)
