# -*- coding: utf-8 -*-
"""全局热键（RegisterHotKey，独立线程消息循环，不用键盘钩子）。"""
import ctypes
import threading
import time
from ctypes import wintypes

from PySide6.QtCore import QThread, Signal

user32 = ctypes.WinDLL('user32', use_last_error=True)
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 1, 2, 4, 8, 0x4000


class MSG(ctypes.Structure):
    _fields_ = [('hwnd', wintypes.HWND), ('message', wintypes.UINT),
                ('wParam', wintypes.WPARAM), ('lParam', wintypes.LPARAM),
                ('time', wintypes.DWORD), ('pt', wintypes.POINT)]


def parse_hotkey(s):
    """'Ctrl+Alt+1' -> (mods, vk)；无效返回 None。"""
    if not s or not str(s).strip():
        return None
    parts = [p.strip().lower() for p in str(s).replace(' ', '').split('+') if p.strip()]
    mods = 0
    vk = None
    for p in parts:
        if p in ('ctrl', 'control'):
            mods |= MOD_CONTROL
        elif p == 'alt':
            mods |= MOD_ALT
        elif p == 'shift':
            mods |= MOD_SHIFT
        elif p in ('win', 'windows'):
            mods |= MOD_WIN
        elif p in ('esc', 'escape'):
            vk = 0x1B
        elif p == 'space':
            vk = 0x20
        elif len(p) == 1 and p.isalnum():
            vk = ord(p.upper())
        elif p.startswith('f') and p[1:].isdigit() and 1 <= int(p[1:]) <= 24:
            vk = 0x6F + int(p[1:])
        else:
            return None
    if vk is None:
        return None
    return mods, vk


class HotkeyThread(QThread):
    triggered = Signal(int)

    def __init__(self, log=None):
        super().__init__()
        self._ops = []
        self._lock = threading.Lock()
        self._stop = False
        self._log = log or (lambda m: None)

    def register(self, hid, spec):
        with self._lock:
            self._ops.append(('reg', hid, spec))

    def register_raw(self, hid, mods, vk):
        with self._lock:
            self._ops.append(('reg_raw', hid, mods, vk))

    def unregister(self, hid):
        with self._lock:
            self._ops.append(('unreg', hid))

    def stop(self):
        self._stop = True

    def run(self):
        msg = MSG()
        while not self._stop:
            ops = []
            with self._lock:
                if self._ops:
                    ops, self._ops = self._ops, []
            for op in ops:
                try:
                    if op[0] == 'reg':
                        parsed = parse_hotkey(op[2])
                        if not parsed:
                            self._log('热键格式无效: %s' % op[2])
                            continue
                        mods, vk = parsed
                        ok = user32.RegisterHotKey(None, op[1], mods | MOD_NOREPEAT, vk)
                        self._log('注册热键 %s -> %s' % (op[2], bool(ok)))
                    elif op[0] == 'reg_raw':
                        ok = user32.RegisterHotKey(None, op[1], op[2] | MOD_NOREPEAT, op[3])
                        self._log('注册热键 raw %s -> %s' % (op[1], bool(ok)))
                    elif op[0] == 'unreg':
                        user32.UnregisterHotKey(None, op[1])
                except Exception as e:
                    self._log('热键操作异常: %s' % e)
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_HOTKEY:
                    self.triggered.emit(int(msg.wParam))
            time.sleep(0.012)
