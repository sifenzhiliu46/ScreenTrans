# -*- coding: utf-8 -*-
"""框选截图覆盖层 + 虚拟桌面抓图。"""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

ACCENT = QColor('#2F7BFF')


def grab_virtual_desktop():
    """返回 (QPixmap 覆盖整个虚拟桌面, 虚拟桌面 QRect, dpr)。"""
    screen = QGuiApplication.primaryScreen()
    vg = screen.virtualGeometry()
    dpr = screen.devicePixelRatio() or 1.0
    pm = QPixmap(int(round(vg.width() * dpr)), int(round(vg.height() * dpr)))
    pm.fill(QColor('#000000'))
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    for s in QGuiApplication.screens():
        try:
            shot = s.grabWindow(0)
        except Exception:
            continue
        if shot.isNull():
            continue
        g = s.geometry()
        target = QRect(g.x() - vg.x(), g.y() - vg.y(), g.width(), g.height())
        p.drawPixmap(target, shot)
    p.end()
    return pm, vg, dpr


class SelectOverlay(QWidget):
    """全屏变暗、拖选矩形。Esc 取消。"""
    done = Signal(object)      # payload dict
    cancelled = Signal()

    def __init__(self, bg_pixmap, virtual_geo):
        super().__init__(None, Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(virtual_geo)
        self._bg = bg_pixmap
        self._origin = None
        self._sel = None
        self._finished = False
        self.setMouseTracking(True)

    # ---------- 绘制 ----------
    def paintEvent(self, ev):
        p = QPainter(self)
        r = self.rect()
        p.drawPixmap(0, 0, self._bg)
        p.fillRect(r, QColor(0, 0, 0, 115))
        if self._sel and self._sel.width() > 1 and self._sel.height() > 1:
            sel = self._sel
            p.save()
            p.setClipRect(sel)
            p.drawPixmap(0, 0, self._bg)
            p.restore()
            pen = QPen(ACCENT)
            pen.setWidth(2)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sel)
            # 尺寸提示
            label = '%d × %d' % (sel.width(), sel.height())
            f = QFont('Microsoft YaHei UI')
            f.setPixelSize(13)
            p.setFont(f)
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(label) + 14
            th = fm.height() + 8
            lx = min(max(4, sel.left()), r.width() - tw - 4)
            ly = sel.top() - th - 4
            if ly < 4:
                ly = min(r.height() - th - 4, sel.bottom() + 6)
            pill = QRect(int(lx), int(ly), int(tw), int(th))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(20, 20, 24, 220))
            p.drawRoundedRect(pill, 6, 6)
            p.setPen(QColor('#FFFFFF'))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)

        # 顶部提示
        hint = '拖选要翻译的区域    Esc 取消'
        f = QFont('Microsoft YaHei UI')
        f.setPixelSize(14)
        p.setFont(f)
        fm = p.fontMetrics()
        hw = fm.horizontalAdvance(hint) + 28
        hh = fm.height() + 14
        hx = (r.width() - hw) // 2
        hy = 24
        pill = QRect(hx, hy, hw, hh)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 20, 24, 225))
        p.drawRoundedRect(pill, 8, 8)
        p.setPen(QColor('#FFFFFF'))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, hint)
        p.end()

    # ---------- 交互 ----------
    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._origin = ev.position().toPoint()
            self._sel = QRect(self._origin, self._origin)
            self.update()

    def mouseMoveEvent(self, ev):
        if self._origin is not None:
            self._sel = QRect(self._origin, ev.position().toPoint()).normalized()
            self.update()

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        self._sel = QRect(self._origin, ev.position().toPoint()).normalized()
        sel = self._sel
        self._origin = None
        if sel.width() < 4 or sel.height() < 4:
            self._cancel()
            return
        self._finish(sel)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self._cancel()
        else:
            super().keyPressEvent(ev)

    def _cancel(self):
        if self._finished:
            return
        self._finished = True
        self.cancelled.emit()
        self.close()

    def _finish(self, sel):
        if self._finished:
            return
        self._finished = True
        dpr = self._bg.devicePixelRatio() or 1.0
        dev = QRectF(sel.x() * dpr, sel.y() * dpr, sel.width() * dpr, sel.height() * dpr).toRect()
        region = self._bg.copy(dev)
        region.setDevicePixelRatio(dpr)
        geo = self.geometry()
        payload = {
            'rect': QRect(geo.x() + sel.x(), geo.y() + sel.y(), sel.width(), sel.height()),
            'size': sel.size(),
            'region_pm': region,
            'dpr': dpr,
        }
        self.done.emit(payload)
        self.close()
