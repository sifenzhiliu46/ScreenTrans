# -*- coding: utf-8 -*-
"""配置与路径管理。"""
import json
import os
import sys
import time


def base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE = base_dir()
CONFIG_PATH = os.path.join(BASE, 'config.json')
HISTORY_PATH = os.path.join(BASE, 'history.json')
LOG_PATH = os.path.join(BASE, 'app.log')
ICON_PATH = os.path.join(BASE, 'app.ico')
DOC_PATH = os.path.join(BASE, '使用文档.html')

DEFAULTS = {
    "api_key": "",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "target_lang": "中文",
    "prompt": "你是专业翻译。把用户给出的文本翻译成{target_lang}，保留数字、专有名词和原有语气。只输出译文，不要解释。",
    "mode": "overlay",          # overlay=覆盖原文 / dim=半透明底板 / bubble=气泡
    "font_family": "Microsoft YaHei UI",
    "font_scale": 0.78,         # 字号相对于 OCR 行框高度的比例
    "hotkey": "Ctrl+Alt+1",     # 留空 = 不设置
    "disable_hotkeys": False,
    "disable_hotkeys_fullscreen": True,
    "auto_copy": False,
    "autostart": True,
}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k in DEFAULTS:
                if k in data:
                    cfg[k] = data[k]
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def append_history(src_texts, dst_texts):
    """把一次翻译保存到 history.json（最多保留 200 条）。"""
    try:
        data = []
        if os.path.exists(HISTORY_PATH):
            with open(HISTORY_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, list):
                data = []
        data.append({
            "time": time.strftime('%Y-%m-%d %H:%M:%S'),
            "source": src_texts,
            "translated": dst_texts,
        })
        data = data[-200:]
        with open(HISTORY_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def clear_history():
    try:
        if os.path.exists(HISTORY_PATH):
            os.remove(HISTORY_PATH)
        return True
    except Exception:
        return False


def log(msg):
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' ' + str(msg) + '\n')
    except Exception:
        pass
