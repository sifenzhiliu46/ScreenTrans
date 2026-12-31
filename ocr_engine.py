# -*- coding: utf-8 -*-
"""本地 OCR（RapidOCR，离线）与段落合并。"""
import numpy as np

_ocr = None


def get_ocr():
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    return _ocr


def qimage_to_bgr(qimg):
    """QImage -> numpy BGR。"""
    from PySide6.QtGui import QImage
    img = qimg.convertToFormat(QImage.Format.Format_RGB888)
    w, h = img.width(), img.height()
    bpl = img.bytesPerLine()
    buf = np.frombuffer(img.constBits(), dtype=np.uint8, count=img.sizeInBytes())
    arr = buf.reshape(h, bpl)[:, :w * 3].reshape(h, w, 3)
    return np.ascontiguousarray(arr[:, :, ::-1])


def recognize(qimg):
    """返回 [{'box': (l,t,r,b), 'text': str, 'score': float}]（坐标为图片像素）。"""
    res, _ = get_ocr()(qimage_to_bgr(qimg))
    items = []
    for row in (res or []):
        try:
            box, text, score = row[0], row[1], row[2]
        except Exception:
            continue
        text = (text or '').strip()
        if not text:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        items.append({
            'box': (min(xs), min(ys), max(xs), max(ys)),
            'text': text,
            'score': float(score),
        })
    return items


def group_paragraphs(items):
    """把 OCR 行按垂直间距/水平重叠合并成段落。返回 [{'box':(l,t,r,b), 'text':str, 'lines':[...]}]。"""
    if not items:
        return []
    items = sorted(items, key=lambda it: (it['box'][1] + it['box'][3]) / 2.0)
    heights = sorted(it['box'][3] - it['box'][1] for it in items)
    lh = max(1.0, heights[len(heights) // 2])
    groups = []
    for it in items:
        l, t, r, b = (float(v) for v in it['box'])
        placed = False
        for g in reversed(groups):
            gl, gt, gr, gb = g['box']
            gap = t - gb
            if -0.4 * lh <= gap <= 1.0 * lh:
                overlap = min(r, gr) - max(l, gl)
                if overlap > 0.35 * min(r - l, gr - gl):
                    g['lines'].append(it)
                    g['box'] = (min(gl, l), min(gt, t), max(gr, r), max(gb, b))
                    placed = True
                    break
        if not placed:
            groups.append({'box': (l, t, r, b), 'lines': [it]})
    for g in groups:
        g['lines'].sort(key=lambda x: x['box'][1])
        parts = []
        for ln in g['lines']:
            t = ln['text']
            if parts:
                prev = parts[-1]
                # 中英混排拼接：两边都是 CJK 时直接连，否则加空格
                if _is_cjk(prev[-1]) and _is_cjk(t[0]):
                    parts[-1] = prev + t
                    continue
                parts.append(' ' + t)
            else:
                parts.append(t)
        g['text'] = ''.join(parts).strip()
    return groups


def _is_cjk(ch):
    o = ord(ch)
    return 0x4E00 <= o <= 0x9FFF or 0x3000 <= o <= 0x30FF or 0xFF00 <= o <= 0xFFEF
