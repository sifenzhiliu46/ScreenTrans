# -*- coding: utf-8 -*-
"""截屏翻译 —— 托盘菜单 + 框选截图 + 本地 OCR + DeepSeek 翻译 + 原位覆盖显示。"""
import ctypes
import os
import sys
import webbrowser
import winreg
from ctypes import wintypes

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, QThread, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QDesktopServices, QGuiApplication, QIcon, QPalette
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

import config as C
from config import log
from hotkeys import HotkeyThread, parse_hotkey
from ui_select import SelectOverlay, grab_virtual_desktop
from ui_result import (LoadingPill, NoticeWindow, ResultOverlay, make_click_through,
                       sample_bg_color)
import ocr_engine
import translator

user32 = ctypes.WinDLL('user32', use_last_error=True)
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = 'ScreenTrans'
SERVER_NAME = 'ScreenTrans_singleton_v1'


class RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long),
                ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', RECT),
                ('rcWork', RECT), ('dwFlags', wintypes.DWORD)]


def foreground_is_fullscreen():
    """前台窗口是否覆盖整个显示器的全屏程序（排除桌面/任务栏/本程序）。"""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False
        if not user32.IsWindowVisible(hwnd):
            return False
        # 最大化窗口的 GetWindowRect 也会铺满显示器，必须排除
        if user32.IsZoomed(hwnd):
            return False
        # 有标题栏（普通/最大化窗口）不算全屏
        style = user32.GetWindowLongW(hwnd, -16)
        if style & 0x00C00000:  # WS_CAPTION
            return False
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        if buf.value in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'TrayNotifyWnd',
                         'Shell_SecondaryTrayWnd'):
            return False
        rc = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return False
        hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if not hmon:
            return False
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        tol = 2
        return (rc.left <= m.left + tol and rc.top <= m.top + tol and
                rc.right >= m.right - tol and rc.bottom >= m.bottom - tol)
    except Exception:
        return False


class PipelineWorker(QThread):
    ok = Signal(object)
    fail = Signal(str)

    def __init__(self, region_image, dpr, action, cfg):
        super().__init__()
        self.img = region_image
        self.dpr = dpr
        self.action = action
        self.cfg = cfg

    def run(self):
        try:
            items = ocr_engine.recognize(self.img)
            paras = ocr_engine.group_paragraphs(items)
            if not paras:
                self.fail.emit('未识别到文字')
                return
            if self.action == 'ocr_copy':
                self.ok.emit({'action': self.action, 'raw': [p['text'] for p in paras]})
                return
            if not (self.cfg.get('api_key') or '').strip():
                self.fail.emit('未配置 DeepSeek API Key：右键托盘图标 → 配置')
                return
            texts = [p['text'] for p in paras]
            trans = translator.translate_paragraphs(texts, self.cfg)
            self.ok.emit({'action': self.action, 'paras': paras, 'trans': trans})
        except Exception as e:
            self.fail.emit(str(e) or e.__class__.__name__)


def dark_palette():
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor('#202024'))
    p.setColor(QPalette.ColorRole.WindowText, QColor('#E8E8EC'))
    p.setColor(QPalette.ColorRole.Base, QColor('#2A2A30'))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor('#26262C'))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor('#2A2A30'))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor('#E8E8EC'))
    p.setColor(QPalette.ColorRole.Text, QColor('#E8E8EC'))
    p.setColor(QPalette.ColorRole.Button, QColor('#2A2A30'))
    p.setColor(QPalette.ColorRole.ButtonText, QColor('#E8E8EC'))
    p.setColor(QPalette.ColorRole.Highlight, QColor('#2F7BFF'))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor('#FFFFFF'))
    p.setColor(QPalette.ColorRole.Link, QColor('#5B8DEF'))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor('#8A8A94'))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText,
                 QPalette.ColorRole.WindowText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor('#6A6A72'))
    return p


class ScreenTransApp(QObject):
    HK_MAIN = 1
    HK_ESC = 2

    def __init__(self, qapp):
        super().__init__()
        self.qapp = qapp
        self.cfg = C.load_config()
        self._esc_users = 0

        self.overlay_select = None
        self.overlay_result = None
        self.notice = None
        self.loading = None
        self.worker = None
        self._sel_payload = None

        # 图标
        if os.path.exists(C.ICON_PATH):
            self.icon = QIcon(C.ICON_PATH)
        else:
            from icon_gen import build_qicon
            self.icon = build_qicon()
        qapp.setWindowIcon(self.icon)

        # 热键线程
        self.hotkeys = HotkeyThread(log=log)
        self.hotkeys.triggered.connect(self._on_hotkey)
        self.hotkeys.start()

        self._make_tray()
        self._apply_hotkey()
        self._apply_autostart()
        log('启动完成')

    # ---------------- 托盘 ----------------
    def _make_tray(self):
        self.tray = QSystemTrayIcon(self.icon)
        self.tray.setToolTip('截屏翻译')
        menu = QMenu()

        def add(label, slot=None, shortcut=None, checkable=False, checked=False):
            text = label + ('\t' + shortcut if shortcut else '')
            act = QAction(text, menu)
            if slot is not None:
                act.triggered.connect(slot)
            if checkable:
                act.setCheckable(True)
                act.setChecked(checked)
            menu.addAction(act)
            return act

        self.act_translate = add('截屏翻译', lambda: self.trigger('translate'),
                                 self._hotkey_label())
        self.act_translate_copy = add('截屏翻译并复制译文',
                                      lambda: self.trigger('translate_copy'))
        self.act_ocr_copy = add('仅OCR识别并复制', lambda: self.trigger('ocr_copy'))
        menu.addSeparator()
        self.act_disable_hk = add('禁用快捷键', self._toggle_disable_hk,
                                  checkable=True,
                                  checked=bool(self.cfg.get('disable_hotkeys')))
        self.act_disable_fs = add('在全屏游戏模式下禁用快捷键', self._toggle_disable_fs,
                                  checkable=True,
                                  checked=bool(self.cfg.get('disable_hotkeys_fullscreen')))
        menu.addSeparator()
        add('清除记录', self._clear_history)
        add('配置', self._open_settings)
        menu.addSeparator()
        add('使用文档', self._open_doc)
        menu.addSeparator()
        add('退出', self.quit)

        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _hotkey_label(self):
        if self.cfg.get('disable_hotkeys'):
            return None
        return (self.cfg.get('hotkey') or '').strip() or None

    def _tray_activated(self, reason):
        try:
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                self.menu.popup(QCursor.pos())
            elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
                self._open_settings()
        except Exception:
            pass

    # ---------------- 热键 ----------------
    def _apply_hotkey(self):
        self.hotkeys.unregister(self.HK_MAIN)
        label = self._hotkey_label()
        if label:
            self.hotkeys.register(self.HK_MAIN, label)
        try:
            self.act_translate.setText('截屏翻译' + ('\t' + label if label else ''))
        except Exception:
            pass

    def _on_hotkey(self, hid):
        try:
            log('收到热键 id=%s' % hid)
            if hid == self.HK_MAIN:
                if self.cfg.get('disable_hotkeys'):
                    return
                if self.cfg.get('disable_hotkeys_fullscreen') and foreground_is_fullscreen():
                    log('全屏程序下忽略热键')
                    return
                self.trigger('translate')
            elif hid == self.HK_ESC:
                self._close_esc_windows()
        except Exception as e:
            log('热键处理异常: %s' % e)

    def _register_esc(self):
        if self._esc_users == 0:
            self.hotkeys.register_raw(self.HK_ESC, 0, 0x1B)
        self._esc_users += 1

    def _release_esc(self):
        self._esc_users = max(0, self._esc_users - 1)
        if self._esc_users == 0:
            self.hotkeys.unregister(self.HK_ESC)

    def _close_esc_windows(self):
        if self.overlay_result is not None:
            self.overlay_result.close()
        if self.notice is not None:
            self.notice.close()

    # ---------------- 主流程 ----------------
    def trigger(self, action):
        log('trigger: %s' % action)
        if self.overlay_select is not None:
            return
        if self.overlay_result is not None:
            self.overlay_result.close()
        if self.notice is not None:
            self.notice.close()
        self._close_loading()
        try:
            full_pm, vgeo, dpr = grab_virtual_desktop()
        except Exception as e:
            self._show_notice('截屏失败：%s' % e)
            return
        ov = SelectOverlay(full_pm, vgeo)
        self.overlay_select = ov
        ov.done.connect(lambda payload: self._on_selected(action, payload))
        ov.cancelled.connect(self._on_select_cancel)
        ov.show()
        ov.raise_()
        ov.activateWindow()
        ov.setFocus()

    def _on_select_cancel(self):
        self.overlay_select = None

    def _on_selected(self, action, payload):
        self.overlay_select = None
        self._sel_payload = payload
        log('选中 %s -> %s' % (payload['rect'], action))
        self._show_loading('识别中…', payload['rect'])
        try:
            img = payload['region_pm'].toImage()
        except Exception as e:
            self._close_loading()
            self._show_notice('截图失败：%s' % e)
            return
        self.worker = PipelineWorker(img, payload['dpr'], action, dict(self.cfg))
        self.worker.ok.connect(self._on_worker_ok)
        self.worker.fail.connect(self._on_worker_fail)
        self.worker.start()

    def _on_worker_ok(self, result):
        self._close_loading()
        payload = self._sel_payload or {}
        rect = payload.get('rect')
        if result.get('action') == 'ocr_copy':
            text = '\n'.join(result.get('raw') or [])
            QGuiApplication.clipboard().setText(text)
            self._toast('已复制 OCR 文字（%d 段）' % len(result.get('raw') or []))
            return
        try:
            dpr = float(payload.get('dpr') or 1.0)
            img = payload['region_pm'].toImage()
            items = []
            for p, tr in zip(result['paras'], result['trans']):
                l, t, r, b = p['box']
                bg = sample_bg_color(img, p['box'])
                items.append({
                    'rect': QRectF(l / dpr, t / dpr, (r - l) / dpr, (b - t) / dpr),
                    'text': tr,
                    'bg': bg,
                    'src': p['text'],
                })
            if self.overlay_result is not None:
                self.overlay_result.close()
            ro = ResultOverlay(rect, payload['region_pm'], items,
                               self.cfg.get('mode', 'overlay'),
                               self.cfg.get('font_family', 'Microsoft YaHei UI'),
                               self.cfg.get('font_scale', 0.78))
            self.overlay_result = ro
            ro.closed.connect(self._on_result_closed)
            self._register_esc()
            ro.show()
            ro.raise_()
            texts = [p['text'] for p in result['paras']]
            trans = result['trans']
            C.append_history(texts, trans)
            copy_out = (result.get('action') == 'translate_copy') or bool(self.cfg.get('auto_copy'))
            if copy_out:
                QGuiApplication.clipboard().setText('\n'.join(trans))
                self._toast('译文已复制到剪贴板')
        except Exception as e:
            log('显示覆盖层异常: %s' % e)
            self._show_notice('显示译文失败：%s' % e)

    def _on_result_closed(self):
        self.overlay_result = None
        self._release_esc()

    def _on_worker_fail(self, msg):
        self._close_loading()
        rect = (self._sel_payload or {}).get('rect')
        self._show_notice(msg or '处理失败', rect)

    # ---------------- 小窗口 ----------------
    def _show_loading(self, text, rect):
        self._close_loading()
        try:
            lp = LoadingPill()
            lp.set_content(text, 13)
            scr = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
            avail = scr.availableGeometry()
            x = min(max(avail.x() + 6, rect.x() + 8), avail.x() + avail.width() - lp.width() - 6)
            y = min(max(avail.y() + 6, rect.y() + 8), avail.y() + avail.height() - lp.height() - 6)
            lp.move(x, y)
            lp.show()
            self.loading = lp
        except Exception:
            pass

    def _close_loading(self):
        if self.loading is not None:
            try:
                self.loading.close()
            except Exception:
                pass
            self.loading = None

    def _show_notice(self, text, rect=None):
        if self.notice is not None:
            try:
                self.notice.close()
            except Exception:
                pass
            self.notice = None
        n = NoticeWindow()
        n.set_content(text, 14, auto_close_ms=6000)
        scr = QGuiApplication.primaryScreen()
        if rect is not None:
            scr = QGuiApplication.screenAt(rect.center()) or scr
        avail = scr.availableGeometry()
        if rect is not None:
            x = min(max(avail.x() + 6, rect.x()), avail.x() + avail.width() - n.width() - 6)
            y = min(max(avail.y() + 6, rect.y()), avail.y() + avail.height() - n.height() - 6)
        else:
            x = avail.x() + avail.width() - n.width() - 18
            y = avail.y() + avail.height() - n.height() - 70
        n.move(x, y)
        n.closed.connect(self._on_notice_closed)
        self.notice = n
        self._register_esc()
        n.show()
        n.raise_()

    def _on_notice_closed(self):
        self.notice = None
        self._release_esc()

    def _toast(self, text):
        try:
            self.tray.showMessage('截屏翻译', text, self.icon, 1800)
        except Exception:
            pass

    # ---------------- 菜单动作 ----------------
    def _toggle_disable_hk(self, checked=None):
        self.cfg['disable_hotkeys'] = bool(self.act_disable_hk.isChecked())
        C.save_config(self.cfg)
        self._apply_hotkey()

    def _toggle_disable_fs(self, checked=None):
        self.cfg['disable_hotkeys_fullscreen'] = bool(self.act_disable_fs.isChecked())
        C.save_config(self.cfg)

    def _clear_history(self):
        C.clear_history()
        self._toast('记录已清除')

    def _open_settings(self):
        from ui_settings import SettingsDialog
        dlg = SettingsDialog(self.cfg)
        if dlg.exec():
            old = dict(self.cfg)
            self.cfg = dlg.result_config()
            C.save_config(self.cfg)
            if (self.cfg.get('hotkey') != old.get('hotkey') or
                    self.cfg.get('disable_hotkeys') != old.get('disable_hotkeys')):
                self._apply_hotkey()
            if self.cfg.get('autostart') != old.get('autostart'):
                self._apply_autostart()
            self._toast('配置已保存')

    def _open_doc(self):
        try:
            if os.path.exists(C.DOC_PATH):
                QDesktopServices.openUrl(QUrl.fromLocalFile(C.DOC_PATH))
            else:
                webbrowser.open('https://platform.deepseek.com')
        except Exception:
            pass

    # ---------------- 开机自启 ----------------
    def _autostart_command(self):
        exe = sys.executable
        if os.path.basename(exe).lower() == 'python.exe':
            cand = os.path.join(os.path.dirname(exe), 'pythonw.exe')
            if os.path.exists(cand):
                exe = cand
        script = os.path.join(C.BASE, 'app.py')
        return '"%s" "%s"' % (exe, script)

    def _apply_autostart(self):
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                    winreg.KEY_SET_VALUE) as k:
                if self.cfg.get('autostart'):
                    winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, self._autostart_command())
                else:
                    try:
                        winreg.DeleteValue(k, RUN_NAME)
                    except FileNotFoundError:
                        pass
        except Exception as e:
            log('开机自启设置失败: %s' % e)

    # ---------------- 单实例 ----------------
    def start_server(self):
        try:
            QLocalServer.removeServer(SERVER_NAME)
        except Exception:
            pass
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._on_second_instance)
        if not self.server.listen(SERVER_NAME):
            log('单实例监听失败')
        return True

    def _on_second_instance(self):
        try:
            conn = self.server.nextPendingConnection()
            if conn is not None:
                conn.waitForReadyRead(150)
                conn.readAll()
                conn.disconnectFromServer()
        except Exception:
            pass
        self._toast('已在运行：右键右下角托盘图标使用菜单')

    # ---------------- 退出 ----------------
    def quit(self):
        try:
            self.hotkeys.stop()
            self.hotkeys.wait(800)
        except Exception:
            pass
        try:
            self.tray.hide()
        except Exception:
            pass
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle('Fusion')
    app.setPalette(dark_palette())

    # 单实例检查：已有实例则通知它并退出
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(300):
        try:
            probe.write(b'show')
            probe.flush()
            probe.waitForBytesWritten(300)
            probe.disconnectFromServer()
        except Exception:
            pass
        log('已有实例在运行，本次启动退出')
        return 0

    controller = ScreenTransApp(app)
    controller.start_server()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
