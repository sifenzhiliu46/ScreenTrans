# -*- coding: utf-8 -*-
"""原位译文覆盖层 / 提示窗 / 加载提示。"""
import ctypes
from ctypes import wintypes

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QPainter, QPen)
from PySide6.QtWidgets import QWidget

user32 = ctypes.WinDLL('user32', use_last_error=True)

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

try:
    _get = user32.GetWindowLongPtrW
    _set = user32.SetWindowLongPtrW
    _get.restype = ctypes.c_longlong
    _get.argtypes = [wintypes.HWND, ctypes.c_int]
    _set.restype = ctypes.c_longlong
    _set.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_longlong]
except AttributeError:  # pragma: no cover
    _get = user32.GetWindowLongW
    _set = user32.SetWindowLongW


def make_click_through(widget):
    """不激活、不抢焦点、鼠标穿透。"""
    try:
        hwnd = int(widget.winId())
        ex = _get(hwnd, GWL_EXSTYLE)
        _set(hwnd, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT |
             WS_EX_TOOLWINDOW | WS_EX_LAYERED)
    except Exception:
        pass


def sample_bg_color(qimg, box_dev):
    """在区域图片（设备像素）里采样 box 附近最常见的颜色，作为覆盖底色。"""
    try:
        from PySide6.QtGui import QImage
        img = qimg.convertToFormat(QImage.Format.Format_RGB888)
        w, h = img.width(), img.height()
        bpl = img.bytesPerLine()
        arr = np.frombuffer(img.constBits(), dtype=np.uint8, count=img.sizeInBytes())
        arr = arr.reshape(h, bpl)[:, :w * 3].reshape(h, w, 3)
        l, t, r, b = box_dev
        l = max(0, int(l)); t = max(0, int(t)); r = min(w, int(r)); b = min(h, int(b))
        if r - l < 2 or b - t < 2:
            return QColor('#FFFFFFFF')
        step_y = max(1, (b - t) // 24)
        step_x = max(1, (r - l) // 60)
        sample = arr[t:b:step_y, l:r:step_x].reshape(-1, 3)
        if sample.size == 0:
            return QColor('#FFFFFF')
        packed = (sample[:, 0].astype(np.int64) << 16) | (sample[:, 1].astype(np.int64) << 8) | sample[:, 2].astype(np.int64)
        vals, counts = np.unique(packed, return_counts=True)
        v = int(vals[int(np.argmax(counts))])
        return QColor((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)
    except Exception:
        return QColor('#FFFFFF')


def _text_color_for(bg):
    lum = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
    return QColor('#111114') if lum > 140 else QColor('#F5F5F5')


def _fit_text(text, w, h, family, scale, min_px=8):
    px = max(min_px, int(round(h * scale)))
    best = None
    while px >= min_px:
        f = QFont(family)
        f.setPixelSize(px)
        fm = QFontMetricsF(f)
        br = fm.boundingRect(QRectF(0, 0, max(1.0, w), 100000.0),
                             int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                             text)
        best = (f, br, px)
        if br.height() <= h + 1.0 and br.width() <= w + 2.0:
            return best
        px -= 1
    return best


class ResultOverlay(QWidget):
    """把译文画在原文位置。"""
    closed = Signal()

    def __init__(self, rect_global, region_pm, items, mode, font_family, font_scale):
        super().__init__(None, Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.Tool |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setGeometry(rect_global)
        self._region = region_pm
        self._items = items
        self._mode = mode
        self._family = font_family
        self._scale = float(font_scale)
        self._shown = False

    def showEvent(self, ev):
        super().showEvent(ev)
        if not self._shown:
            self._shown = True
            make_click_through(self)

    def closeEvent(self, ev):
        self.closed.emit()
        super().closeEvent(ev)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        r = QRectF(self.rect())
        if self._mode in ('overlay', 'dim'):
            p.drawPixmap(self.rect(), self._region)
        for it in self._items:
            rect = it['rect']  # QRectF 逻辑坐标（相对本窗口）
            text = it.get('text') or ''
            if not text.strip():
                continue
            pad = 2.0
            bx = rect.adjusted(-pad, -pad, pad, pad)
            box_w = max(4.0, bx.width())
            box_h = max(4.0, bx.height())
            f, br, px = _fit_text(text, box_w, box_h, self._family, self._scale)
            # 用译文自身高度决定底板（覆盖模式允许向下扩展）
            draw_h = max(box_h, min(br.height(), r.height() - bx.top()))
            if self._mode == 'bubble':
                brect = QRectF(bx.left(), bx.top(), max(box_w, br.width() + 12), br.height() + 8)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(24, 24, 28, 242))
                p.drawRoundedRect(brect, 5, 5)
                p.setFont(f)
                p.setPen(QColor('#FFFFFF'))
                flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                p.drawText(brect.adjusted(5, 3, -5, -3), flags, text)
                continue
            bg = it.get('bg')
            if bg is None:
                bg = QColor('#FFFFFF')
            if self._mode == 'dim':
                col = QColor(bg)
                col.setAlpha(200)
            else:
                col = QColor(bg)
                col.setAlpha(255)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            patch = QRectF(bx.left(), bx.top(), bx.width(), draw_h)
            p.drawRect(patch)
            p.setFont(f)
            p.setPen(_text_color_for(bg))
            flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            ty = bx.top() + max(0.0, (box_h - br.height()) / 2.0)
            p.drawText(QRectF(bx.left(), ty, box_w, max(br.height(), box_h)), flags, text)
        p.end()


class _Pill(QWidget):
    """圆角深色提示胶囊（不抢焦点、鼠标穿透）。"""
    closed = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.Tool |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._text = ''
        self._font = QFont('Microsoft YaHei UI')
        self._font.setPixelSize(14)
        self._shown = False
        self._auto_ms = 0

    def showEvent(self, ev):
        super().showEvent(ev)
        if not self._shown:
            self._shown = True
            make_click_through(self)

    def closeEvent(self, ev):
        self.closed.emit()
        super().closeEvent(ev)

    def set_content(self, text, px=14, auto_close_ms=0):
        self._text = text
        self._font.setPixelSize(px)
        self._auto_ms = auto_close_ms
        self._relayout()
        self.update()
        if self._auto_ms > 0:
            QTimer.singleShot(self._auto_ms, self.close)

    def _relayout(self):
        fm = QFontMetricsF(self._font)
        max_w = 420.0
        br = fm.boundingRect(QRectF(0, 0, max_w, 10000),
                             int(Qt.TextFlag.TextWordWrap), self._text) if self._text else QRectF(0, 0, 10, 10)
        w = int(min(max(br.width() + 26, 60), max_w + 26))
        h = int(br.height() + 18)
        self.resize(w, h)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(24, 24, 28, 235))
        p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        p.setPen(QColor('#FFFFFF'))
        p.setFont(self._font)
        p.drawText(QRectF(self.rect()).adjusted(13, 9, -13, -9),
                   int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignCenter), self._text)
        p.end()


class NoticeWindow(_Pill):
    pass


class LoadingPill(_Pill):
    pass
