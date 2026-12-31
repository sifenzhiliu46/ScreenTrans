# -*- coding: utf-8 -*-
"""DeepSeek（OpenAI 兼容接口）翻译。"""
import json
import re

import requests


class TranslateError(Exception):
    pass


def _endpoint(base_url):
    base = (base_url or 'https://api.deepseek.com').strip().rstrip('/')
    if base.endswith('/chat/completions'):
        return base
    if base.endswith('/v1'):
        return base + '/chat/completions'
    return base + '/chat/completions'


def _system_prompt(cfg):
    p = cfg.get('prompt') or ''
    return p.replace('{target_lang}', cfg.get('target_lang') or '中文')


def _chat(messages, cfg):
    key = (cfg.get('api_key') or '').strip()
    if not key:
        raise TranslateError('未配置 DeepSeek API Key（托盘右键 → 配置）')
    model = (cfg.get('model') or 'deepseek-chat').strip()
    try:
        r = requests.post(
            _endpoint(cfg.get('base_url')),
            headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
            json={'model': model, 'messages': messages, 'temperature': 0.2, 'stream': False},
            timeout=60,
        )
    except requests.Timeout:
        raise TranslateError('翻译请求超时，请检查网络')
    except requests.RequestException as e:
        raise TranslateError('网络请求失败：%s' % e.__class__.__name__)
    if r.status_code != 200:
        msg = ''
        try:
            j = r.json()
            msg = (j.get('error') or {}).get('message') or ''
        except Exception:
            pass
        if not msg:
            msg = (r.text or '')[:200]
        raise TranslateError('API 错误 %s：%s' % (r.status_code, msg))
    try:
        content = r.json()['choices'][0]['message']['content'] or ''
    except Exception:
        raise TranslateError('API 返回格式异常')
    return content


def translate_single(text, cfg):
    text = (text or '').strip()
    if not text:
        return ''
    out = _chat([
        {'role': 'system', 'content': _system_prompt(cfg)},
        {'role': 'user', 'content': text},
    ], cfg)
    return out.strip()


def _parse_json_array(content):
    s = (content or '').strip()
    s = re.sub(r'^```(?:json)?', '', s).strip()
    s = re.sub(r'```$', '', s).strip()
    a, b = s.find('['), s.rfind(']')
    if a < 0 or b <= a:
        return None
    try:
        data = json.loads(s[a:b + 1])
    except Exception:
        return None
    if isinstance(data, list):
        return [str(x) if x is not None else '' for x in data]
    return None


def translate_paragraphs(texts, cfg):
    """批量翻译段落；返回等长译文列表。"""
    texts = [str(t or '') for t in texts]
    if not texts:
        return []
    if len(texts) == 1:
        return [translate_single(texts[0], cfg)]

    lang = cfg.get('target_lang') or '中文'
    sys = (
        '你是翻译引擎。输入是一个 JSON 字符串数组，请把每一项翻译成%s。'
        '只输出一个 JSON 字符串数组：长度、顺序与输入完全一致，'
        '不要 markdown 代码块，不要任何解释。' % lang
    )
    content = _chat([
        {'role': 'system', 'content': sys},
        {'role': 'user', 'content': json.dumps(texts, ensure_ascii=False)},
    ], cfg)
    arr = _parse_json_array(content)
    if arr is not None and len(arr) == len(texts):
        return [a.strip() for a in arr]
    # 回退：逐段翻译
    out = []
    for t in texts:
        out.append(translate_single(t, cfg))
    return out
