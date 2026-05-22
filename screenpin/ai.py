"""AI 分析模块

- OCR 文字提取（rapidocr ONNX，引擎常驻内存）
- LLM 流式分析（兼容 OpenAI 接口格式，逐 token 返回，不干等）
"""

import json
import threading
from PIL import Image


class AIAnalyzer:
    """OCR + LLM 分析器"""

    def __init__(self, config: dict):
        self._config = config
        self._ocr_engine = None
        self._ocr_lock = threading.Lock()

    # ── OCR（异步，后台线程）────────────────────────────────

    def ocr_extract_async(self, image: Image.Image, on_done):
        """后台执行 OCR，完成回调 on_done(text)"""
        threading.Thread(target=self._ocr_worker, args=(image, on_done), daemon=True).start()

    def _ocr_worker(self, image, on_done):
        with self._ocr_lock:
            if self._ocr_engine is None:
                try:
                    from rapidocr import RapidOCR
                    self._ocr_engine = RapidOCR()
                except ImportError:
                    on_done('[错误] 缺少 rapidocr 库')
                    return
                except Exception as e:
                    self._ocr_engine = None
                    on_done(f'[OCR 初始化失败] {e}')
                    return

        try:
            import numpy as np
            arr = np.array(image.convert('RGB'))
            output = self._ocr_engine(arr)
        except Exception as e:
            on_done(f'[OCR 识别失败] {e}')
            return

        if output.txts is None or len(output.txts) == 0:
            on_done('[未检测到文字]')
            return

        lines = [str(t).strip() for t in output.txts if str(t).strip()]
        on_done('\n'.join(lines) if lines else '[未检测到文字]')

    # ── LLM 流式分析 ──────────────────────────────────────

    def analyze_stream(self, text: str, on_token, on_done, on_error,
                       prompt: str | None = None):
        """流式 LLM 分析：
        - on_token(chunk)  每收到一段文字就回调
        - on_done()        全部完成
        - on_error(msg)    出错
        """
        if not self._config.get('api_key'):
            on_error('请先配置 API Key（控制面板 → API 设置）')
            return
        if not text.strip() or text.startswith('[未检测到') or text.startswith('[OCR') or text.startswith('[错误'):
            on_error('没有可分析的文字内容')
            return

        prompt = prompt or self._config['analysis_prompt']

        threading.Thread(
            target=self._stream_api,
            args=(prompt + '\n' + text, on_token, on_done, on_error),
            daemon=True,
        ).start()

    def _stream_api(self, user_message, on_token, on_done, on_error):
        import requests

        headers = {
            'Authorization': f'Bearer {self._config["api_key"]}',
            'Content-Type': 'application/json',
        }
        payload = {
            'model': self._config['model'],
            'messages': [
                {'role': 'system', 'content': '你是一位严谨的学术研究助手，擅长分析论文内容。'},
                {'role': 'user', 'content': user_message},
            ],
            'max_tokens': 1500,
            'temperature': 0.3,
            'stream': True,
        }
        try:
            resp = requests.post(
                f'{self._config["api_base"]}/chat/completions',
                headers=headers,
                json=payload,
                stream=True,
                timeout=(10, 60),
            )
            if resp.status_code != 200:
                on_error(f'API 错误 ({resp.status_code}): {resp.text[:300]}')
                return

            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith('data: '):
                    continue
                data = line[6:].strip()
                if data == '[DONE]':
                    on_done()
                    return
                try:
                    chunk = json.loads(data)
                    delta = chunk['choices'][0].get('delta', {})
                    content = delta.get('content', '')
                    if content:
                        on_token(content)
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
            on_done()
        except requests.exceptions.Timeout:
            on_error('请求超时，请检查网络')
        except Exception as e:
            on_error(f'请求失败: {e}')
