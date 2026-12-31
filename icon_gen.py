# -*- coding: utf-8 -*-
"""生成托盘/快捷方式图标（app.ico + app.png）与 QIcon。"""
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QIcon, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap)


def render_icon(size):
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    m = size * 0.06
    rect = QRectF(m, m, size - 2 * m, size - 2 * m)
    radius = size * 0.24
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)

    grad = QLinearGradient(QPointF(0, 0), QPointF(size, size))
    grad.setColorAt(0.0, QColor('#2F7BFF'))
    grad.setColorAt(1.0, QColor('#7A4BFF'))
    p.fillPath(path, grad)

    # 顶部柔光
    hl = QLinearGradient(QPointF(0, m), QPointF(0, size * 0.55))
    hl.setColorAt(0.0, QColor(255, 255, 255, 60))
    hl.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.save()
    p.setClipPath(path)
    p.fillRect(rect, hl)
    p.restore()

    # 细描边
    pen = QPen(QColor(255, 255, 255, 45))
    pen.setWidthF(max(0.8, size * 0.035))
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)

    # 汉字“译”
    f = QFont('Microsoft YaHei UI')
    f.setBold(True)
    f.setPixelSize(int(size * 0.58))
    p.setFont(f)
    p.setPen(QColor(255, 255, 255, 245))
    p.drawText(rect.adjusted(0, -size * 0.02, 0, 0), Qt.AlignmentFlag.AlignCenter, '译')

    # 小箭头点缀（右下角）
    if size >= 32:
        pen2 = QPen(QColor(255, 255, 255, 230))
        pen2.setWidthF(max(1.2, size * 0.055))
        pen2.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen2.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen2)
        cx = size * 0.80
        cy = size * 0.80
        r = size * 0.10
        p.drawLine(QPointF(cx - r * 0.7, cy - r * 0.7), QPointF(cx + r * 0.7, cy + r * 0.7))
        p.drawLine(QPointF(cx + r * 0.7, cy + r * 0.7), QPointF(cx + r * 0.7, cy - r * 0.1))
        p.drawLine(QPointF(cx + r * 0.7, cy + r * 0.7), QPointF(cx - r * 0.1, cy + r * 0.7))
    p.end()
    return img


def _png_bytes(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, 'PNG')
    buf.close()
    return bytes(ba)


def write_ico(path):
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [(s, _png_bytes(render_icon(s))) for s in sizes]
    out = bytearray()
    out += struct.pack('<HHH', 0, 1, len(imgs))  # ICONDIR
    offset = 6 + 16 * len(imgs)
    for s, data in imgs:
        w = 0 if s >= 256 else s
        h = 0 if s >= 256 else s
        out += struct.pack('<BBBBHHII', w, h, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for _, data in imgs:
        out += data
    with open(path, 'wb') as f:
        f.write(bytes(out))


def build_qicon():
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap.fromImage(render_icon(s))
        icon.addPixmap(pm)
    return icon


def main():
    app = QGuiApplication(sys.argv)
    base = os.path.dirname(os.path.abspath(__file__))
    ico = os.path.join(base, 'app.ico')
    png = os.path.join(base, 'app.png')
    write_ico(ico)
    render_icon(256).save(png, 'PNG')
    print('wrote', ico, png)
    _ = app


if __name__ == '__main__':
    main()
