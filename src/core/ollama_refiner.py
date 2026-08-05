"""Ollama LLM 整理模块 - 调用 Ollama API 整理口语文本"""

import requests


# 轻度整理 system prompt
SYSTEM_PROMPT = """你是一个语音文本校对助手。请对用户的转写文本做最小程度的修改：
1. 只需要补充必要的标点符号（句号、逗号、问号、感叹号）
2. 修正明显影响理解的错别字（如"的地得"混淆、"那那"重复等）
3. 不要删除语气词（嗯、啊、这个、那个等），保持口语原貌
4. 不要合并或拆分句子，保持原句结构
5. 不要重新组织段落或添加任何内容
6. 只输出修改后的文本，不要任何解释或前缀标记"""


class OllamaRefiner:
    """Ollama LLM 文本整理器"""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "qwen2.5:7b", timeout: int = 60):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def refine(self, raw_text: str, timeout: int = None) -> str:
        """
        调用 Ollama 整理文本
        返回整理后的文本
        如果调用失败，返回原文（降级策略）
        """
        if not raw_text.strip():
            return raw_text

        to = timeout if timeout is not None else self.timeout
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": raw_text,
                    "system": SYSTEM_PROMPT,
                    "stream": False,
                    "options": {
                        "temperature": 0.3,
                        "num_predict": 2000
                    }
                },
                timeout=to
            )
            response.raise_for_status()
            result = response.json()
            refined = result.get("response", "").strip()
            return refined if refined else raw_text

        except requests.exceptions.ConnectionError:
            return raw_text
        except requests.exceptions.Timeout:
            return raw_text
        except Exception:
            return raw_text

    def is_available(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=3)
            return response.status_code == 200
        except Exception:
            return False
