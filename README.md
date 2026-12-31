<p align="center"><img src="app.png" width="96" alt="图标"></p>

# 截屏翻译（ScreenTrans）

Windows 托盘小工具：**框选截图 → 本地离线 OCR → DeepSeek 翻译 → 把译文直接覆盖显示在原文位置**，按 `Esc` 关闭覆盖层，焦点始终留在原来的窗口。

- 无主窗口，常驻右下角托盘，右键「译」图标弹出文字菜单（类似 PixPin 的交互，纯鼠标可用）
- OCR 用 [RapidOCR](https://github.com/RapidAI/RapidOCR) 本地离线识别（中英混合），不联网、不要钱
- 翻译走 DeepSeek（OpenAI 兼容接口），Key 只存在本机 `config.json`
- 覆盖层不激活、不抢焦点、鼠标穿透；`Esc` 关闭（临时注册，关闭即注销）
- 三种显示方式：覆盖原文（默认）/ 半透明底板 / 气泡
- 可选快捷键：默认 `Ctrl+Alt+1`（可以在配置里改/清空，或托盘菜单勾「禁用快捷键」）

## 截图 / 界面

| 框选 | 原位覆盖 |
|---|---|
| 全屏变暗、拖选矩形、显示尺寸提示、`Esc` 取消 | 用原背景色盖住原文，把译文画进同一行框，自动缩放字号 |

（把 `selftest.py` 的结果图补到这里即可，或直接运行自测查看效果）

## 使用

1. 右键右下角托盘「译」图标 → **截屏翻译**
2. 拖选要翻译的区域
3. 等 1~3 秒：本地 OCR + DeepSeek 翻译，译文原位覆盖
4. 按 `Esc` 关闭覆盖层

托盘菜单：

```
截屏翻译                       Ctrl+Alt+1
截屏翻译并复制译文
仅OCR识别并复制                 ← 纯本地，不调 API
──────────────
禁用快捷键                     ☑
在全屏游戏模式下禁用快捷键        ☑
──────────────
清除记录                        ← 清 history.json
配置                            ← Key / 模型 / 语言 / 显示方式 / 字体字号 / 快捷键 / 开机自启
──────────────
使用文档
──────────────
退出
```

左键单击托盘图标也会弹出同一个菜单；双击打开配置。

## 配置 DeepSeek

1. 到 <https://platform.deepseek.com> 申请 API Key（`sk-` 开头）
2. 托盘右键「译」→ **配置** → 粘贴 Key → 点 **测试翻译连接** → 保存
3. 默认 `Base URL = https://api.deepseek.com`，`model = deepseek-chat`；任何 OpenAI 兼容接口/带视觉的模型服务都可以填这里接上

> 没填 Key 时：「截屏翻译」会提示未配置，「仅OCR识别并复制」仍可正常使用（纯离线）。

## 安装 / 运行

要求：Windows 10/11（64 位），Python 3.10+。

```bash
git clone https://github.com/sifenzhiliu46/ScreenTrans.git
cd ScreenTrans
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pythonw app.py
```

首次启动会自动：
- 在 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 写入开机自启项（可在配置里关）
- 注册热键 `Ctrl+Alt+1`（日志在 `app.log`）
- 显示托盘图标（Win11 若在 `^` 里收着，拖出来即可）

配置文件 `config.json` 首次保存时生成；字段含义见 `config.py` 的 `DEFAULTS`。
（`config.json`、`history.json`、`app.log` 已加入 `.gitignore`，不会提交。）

## 文件结构

| 文件 | 说明 |
|---|---|
| `app.py` | 入口：托盘、菜单、热键分发、翻译流程、开机自启、单实例 |
| `ui_select.py` | 虚拟桌面抓图 + 框选覆盖层（拖选 / 尺寸提示 / Esc 取消） |
| `ui_result.py` | 原位译文覆盖层、提示胶囊、加载胶囊、背景色采样 |
| `ui_settings.py` | 配置窗口（含「测试翻译连接」） |
| `ocr_engine.py` | RapidOCR 识别 + 行/段落合并 |
| `translator.py` | DeepSeek（OpenAI 兼容 `/chat/completions`）批量翻译 |
| `hotkeys.py` | `RegisterHotKey` 线程（非键盘钩子） |
| `config.py` | 配置默认值 / 读写 / 记录 / 日志 |
| `icon_gen.py` | 用 QPainter 生成 `app.ico` / `app.png` |
| `selftest.py` | 自测：假网页 → 框选层 → OCR → 假翻译 → 三种覆盖模式截图 |
| `使用文档.html` | 托盘菜单「使用文档」打开的本地说明页 |

## 已知限制

- 原位是按 OCR 行框近似对齐：竖排、艺术字、复杂表格/多栏可能对不齐；认不出的字没法替换
- 译文比原文长时自动缩字号/换行，极端长句可能超出原框
- OCR 每行识别错字会照错字翻译；重新框选更清晰的区域即可
- Esc 只在有覆盖层/提示窗显示时临时注册，不常驻

## License

MIT
