# -*- coding: utf-8 -*-
"""自测：生成一张假“网页”，模拟框选 → OCR → 假翻译 → 原位覆盖，并截图检查渲染。"""
import os
import sys
import time

from PySide6.QtCore import QEventLoop, QPoint, QRect, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import ocr_engine
from ui_result import ResultOverlay, sample_bg_color
from ui_select import SelectOverlay, grab_virtual_desktop

MOCK = {
    'Settings are saved automatically.': '设置会自动保存。',
    'Press Esc to close the overlay.': '按 Esc 关闭覆盖层。',
    'Screenshot translation with DeepSeek API.': '使用 DeepSeek API 的截屏翻译。',
    'Drag to select the area to translate.': '拖选要翻译的区域。',
}


def translate_mock(text):
    t = text.strip()
    if t in MOCK:
        return MOCK[t]
    return '【译文】' + t


class Backdrop(QWidget):
    def __init__(self, pix):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self._pix = pix
        self.setGeometry(160, 140, pix.width(), pix.height())

    def paintEvent(self, ev):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pix)
        p.end()


def make_target():
    w, h = 860, 420
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor('#F4F6FA'))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    # 画一个卡片背景
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('#FFFFFF'))
    p.drawRoundedRect(QRectF(24, 24, w - 48, h - 48), 14, 14)
    f = QFont('Segoe UI')
    f.setPixelSize(27)
    p.setFont(f)
    p.setPen(QColor('#1B2330'))
    lines = [
        'Settings are saved automatically.',
        'Press Esc to close the overlay.',
        'Screenshot translation with DeepSeek API.',
    ]
    y = 76
    for ln in lines:
        p.drawText(QPoint(60, y), ln)
        y += 62
    f2 = QFont('Microsoft YaHei UI')
    f2.setPixelSize(27)
    p.setFont(f2)
    p.drawText(QPoint(60, y), 'Drag to select the area to translate.')
    p.end()
    return QPixmap.fromImage(img)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main():
    app = QApplication(sys.argv)
    target = make_target()
    bd = Backdrop(target)
    bd.show()
    wait(500)

    # 1) 全屏抓图
    full_pm, vgeo, dpr = grab_virtual_desktop()
    print('virtual', vgeo, 'dpr', dpr)

    # 2) 框选覆盖层渲染测试（手动指定选区）
    sel_ov = SelectOverlay(full_pm, vgeo)
    sel_rect = QRect(160, 140, target.width(), target.height())
    sel_ov._sel = sel_rect.translated(-vgeo.topLeft())
    sel_ov.show()
    wait(250)
    sel_ov.grab().save(os.path.join(BASE, 'selftest_select.png'))
    sel_ov.close()
    wait(150)

    # 3) 取选区并 OCR
    region_dev = QRectF(sel_rect.x() * dpr, sel_rect.y() * dpr,
                        sel_rect.width() * dpr, sel_rect.height() * dpr).toRect()
    region_pm = full_pm.copy(region_dev)
    region_pm.setDevicePixelRatio(dpr)
    qimg = region_pm.toImage()
    t0 = time.time()
    items = ocr_engine.recognize(qimg)
    print('ocr time %.2fs, items %d' % (time.time() - t0, len(items)))
    paras = ocr_engine.group_paragraphs(items)
    for p in paras:
        print('  ', [round(v) for v in p['box']], repr(p['text']))
    assert paras, 'ocr no text'

    out_items = []
    for p in paras:
        l, t, r, b = p['box']
        bg = sample_bg_color(qimg, p['box'])
        out_items.append({
            'rect': QRectF(l / dpr, t / dpr, (r - l) / dpr, (b - t) / dpr),
            'text': translate_mock(p['text']),
            'bg': bg,
            'src': p['text'],
        })

    for mode in ('overlay', 'dim', 'bubble'):
        ro = ResultOverlay(sel_rect, region_pm, out_items, mode,
                           'Microsoft YaHei UI', 0.78)
        ro.show()
        wait(500)
        shot = QApplication.primaryScreen().grabWindow(0)
        shot.save(os.path.join(BASE, 'selftest_result_%s.png' % mode))
        ro.close()
        wait(200)
    bd.close()
    wait(200)
    print('SELFTEST OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
