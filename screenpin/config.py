"""配置管理模块

API 设置持久化到 %APPDATA%/ScreenPin/config.json。
"""

import json
import os

_CONFIG_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'ScreenPin')
_CONFIG_PATH = os.path.join(_CONFIG_DIR, 'config.json')

DEFAULT = {
    'api_base': 'https://api.deepseek.com/v1',
    'api_key': '',
    'model': 'deepseek-chat',
    'analysis_prompt': (
        '你是一位学术研究助手。请分析以下从论文图片中提取的文字内容：\n'
        '1. 简要总结核心观点\n'
        '2. 指出关键术语或数据\n'
        '3. 如有图表标题，解释其含义\n\n'
        '文字内容如下：\n'
    ),
}


def load() -> dict:
    """加载配置，合并默认值"""
    cfg = DEFAULT.copy()
    if os.path.exists(_CONFIG_PATH):
        try:
            with open(_CONFIG_PATH, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            cfg.update(saved)
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def save(cfg: dict):
    os.makedirs(_CONFIG_DIR, exist_ok=True)
    with open(_CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
