# -*- coding: utf-8 -*-
"""配置窗口。"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QVBoxLayout)


class SettingsDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle('截屏翻译 - 配置')
        self.setMinimumWidth(520)
        self._cfg = dict(cfg)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setSpacing(10)

        self.ed_key = QLineEdit()
        self.ed_key.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.ed_key.setPlaceholderText('sk-...（platform.deepseek.com 申请）')
        form.addRow('DeepSeek API Key：', self.ed_key)

        self.ed_base = QLineEdit()
        self.ed_base.setPlaceholderText('https://api.deepseek.com')
        form.addRow('Base URL：', self.ed_base)

        self.ed_model = QLineEdit()
        self.ed_model.setPlaceholderText('deepseek-chat')
        form.addRow('模型：', self.ed_model)

        self.ed_lang = QLineEdit()
        self.ed_lang.setPlaceholderText('中文')
        form.addRow('目标语言：', self.ed_lang)

        self.ed_prompt = QLineEdit()
        self.ed_prompt.setPlaceholderText('{target_lang} 会替换为目标语言')
        form.addRow('提示词：', self.ed_prompt)

        self.cb_mode = QComboBox()
        self.cb_mode.addItem('覆盖原文', 'overlay')
        self.cb_mode.addItem('半透明底板（原文隐约可见）', 'dim')
        self.cb_mode.addItem('气泡（不遮原文）', 'bubble')
        form.addRow('译文显示：', self.cb_mode)

        self.ed_font = QLineEdit()
        form.addRow('字体：', self.ed_font)

        self.sp_scale = QDoubleSpinBox()
        self.sp_scale.setRange(0.4, 1.3)
        self.sp_scale.setSingleStep(0.05)
        self.sp_scale.setDecimals(2)
        form.addRow('字号比例：', self.sp_scale)

        self.ed_hotkey = QLineEdit()
        self.ed_hotkey.setPlaceholderText('例如 Ctrl+Alt+1；留空 = 不设置')
        form.addRow('截屏翻译快捷键：', self.ed_hotkey)

        self.ck_copy = QCheckBox('翻译完成后自动复制译文到剪贴板')
        form.addRow('', self.ck_copy)

        self.ck_fullscreen = QCheckBox('在全屏游戏/全屏程序下禁用快捷键')
        form.addRow('', self.ck_fullscreen)

        self.ck_autostart = QCheckBox('开机自动启动')
        form.addRow('', self.ck_autostart)

        # 测试连接
        row = QHBoxLayout()
        self.btn_test = QPushButton('测试翻译连接')
        self.lb_test = QLabel('')
        self.lb_test.setWordWrap(True)
        self.lb_test.setStyleSheet('color:#9aa0a6;')
        row.addWidget(self.btn_test)
        row.addWidget(self.lb_test, 1)
        form.addRow('', row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('保存')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(buttons)

        self._fill()

        self.btn_test.clicked.connect(self._on_test)

    def _fill(self):
        c = self._cfg
        self.ed_key.setText(c.get('api_key', ''))
        self.ed_base.setText(c.get('base_url', ''))
        self.ed_model.setText(c.get('model', ''))
        self.ed_lang.setText(c.get('target_lang', ''))
        self.ed_prompt.setText(c.get('prompt', ''))
        idx = self.cb_mode.findData(c.get('mode', 'overlay'))
        self.cb_mode.setCurrentIndex(idx if idx >= 0 else 0)
        self.ed_font.setText(c.get('font_family', ''))
        self.sp_scale.setValue(float(c.get('font_scale', 0.78)))
        self.ed_hotkey.setText(c.get('hotkey', ''))
        self.ck_copy.setChecked(bool(c.get('auto_copy', False)))
        self.ck_fullscreen.setChecked(bool(c.get('disable_hotkeys_fullscreen', True)))
        self.ck_autostart.setChecked(bool(c.get('autostart', True)))

    def _current(self):
        c = dict(self._cfg)
        c['api_key'] = self.ed_key.text().strip()
        c['base_url'] = self.ed_base.text().strip() or 'https://api.deepseek.com'
        c['model'] = self.ed_model.text().strip() or 'deepseek-chat'
        c['target_lang'] = self.ed_lang.text().strip() or '中文'
        c['prompt'] = self.ed_prompt.text().strip() or c.get('prompt', '')
        c['mode'] = self.cb_mode.currentData()
        c['font_family'] = self.ed_font.text().strip() or 'Microsoft YaHei UI'
        c['font_scale'] = float(self.sp_scale.value())
        c['hotkey'] = self.ed_hotkey.text().strip()
        c['auto_copy'] = bool(self.ck_copy.isChecked())
        c['disable_hotkeys_fullscreen'] = bool(self.ck_fullscreen.isChecked())
        c['autostart'] = bool(self.ck_autostart.isChecked())
        return c

    def _on_test(self):
        from translator import translate_single, TranslateError
        cfg = self._current()
        self.btn_test.setEnabled(False)
        self.lb_test.setText('测试中…')
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        try:
            out = translate_single('Hello, world! This is a test.', cfg)
            self.lb_test.setStyleSheet('color:#4ade80;')
            self.lb_test.setText('连接成功：' + out[:60])
        except TranslateError as e:
            self.lb_test.setStyleSheet('color:#f87171;')
            self.lb_test.setText(str(e))
        except Exception as e:
            self.lb_test.setStyleSheet('color:#f87171;')
            self.lb_test.setText('失败：%s' % e)
        finally:
            self.btn_test.setEnabled(True)

    def _on_save(self):
        from hotkeys import parse_hotkey
        c = self._current()
        if c['hotkey'] and parse_hotkey(c['hotkey']) is None:
            QMessageBox.warning(self, '格式不对',
                                '快捷键格式无效，例如：Ctrl+Alt+1 或 F9；留空表示不设置。')
            return
        self._cfg = c
        self.accept()

    def result_config(self):
        return self._cfg
