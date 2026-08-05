"""Qwen3-ASR 转写模块 - 使用 Qwen3-ASR-1.7B 进行语音转文字"""

import os
import torch


class Qwen3ASRTranscriber:
    """Qwen3-ASR 语音转文字引擎"""

    def __init__(self, model_path: str, language: str = "zh", device: str = "cuda",
                 hotwords: list = None, post_replace: dict = None,
                 post_replace_regex: dict = None):
        self.language = language
        self.model_path = model_path
        self.device = device
        self.hotwords = list(hotwords or [])
        self.post_replace = dict(post_replace or {})
        self.post_replace_regex = dict(post_replace_regex or {})
        self.model = None
        self._load_model()

    def _load_model(self):
        """加载 Qwen3-ASR 模型"""
        try:
            if not os.path.exists(self.model_path):
                raise FileNotFoundError(f"模型路径不存在: {self.model_path}")

            print(f"Qwen3-ASR 模型路径: {self.model_path}")
            print("正在加载模型: Qwen3-ASR-1.7B")
            print(f"设备: {self.device}")

            from qwen_asr import Qwen3ASRModel

            device_map = f"{self.device}:0" if self.device == "cuda" else self.device
            self.model = Qwen3ASRModel.from_pretrained(
                self.model_path,
                dtype=torch.bfloat16,
                device_map=device_map,
            )
            print(f"Qwen3-ASR 模型加载完成 (设备: {self.device})")

        except ImportError:
            raise RuntimeError(
                "请先安装 qwen-asr 包: pip install -U qwen-asr"
            )
        except Exception as e:
            raise RuntimeError(f"Qwen3-ASR 模型加载失败: {e}")

    def transcribe(self, audio_path: str) -> str:
        """转写音频文件，返回文本"""
        if not self.model:
            raise RuntimeError("Qwen3-ASR 模型未加载")

        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        try:
            # 语言映射
            lang_map = {
                "zh": "Chinese",
                "en": "English",
                "yue": "Cantonese",
                "ja": "Japanese",
                "ko": "Korean",
            }
            lang = lang_map.get(self.language, None)

            # 热词注入：context 会作为 system prompt 传给模型。
            # 必须用自然语言指令格式，逗号列表会被模型忽略（根因！）
            context = None
            if self.hotwords:
                context = (
                    "本段语音中可能出现以下专有名词，请准确识别并保留原文大小写："
                    + "、".join(self.hotwords)
                )

            results = self.model.transcribe(
                audio=audio_path,
                context=context,
                language=lang,
            )
            text = results[0].text.strip()
            # 后处理纠错（兜底：模型没识别对时的最终修正）
            text = self._apply_post_replace(text)
            return text

        except Exception as e:
            raise RuntimeError(f"Qwen3-ASR 转写失败: {e}")

    def _apply_post_replace(self, text: str) -> str:
        """后处理纠错：把常见误识别替换成正确词

        优先级：
        1. regex 规则（带边界，避免误伤正常中文；忽略大小写）
        2. 普通字符串替换（按长度降序）
        """
        if not text:
            return text

        # 1. 正则规则（支持 lookbehind/lookahead 边界，IGNORECASE 兜英文变体大小写）
        if self.post_replace_regex:
            import re
            for pattern, repl in self.post_replace_regex.items():
                try:
                    text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
                except re.error:
                    pass

        # 2. 普通替换
        if self.post_replace:
            for wrong in sorted(self.post_replace.keys(), key=len, reverse=True):
                text = text.replace(wrong, self.post_replace[wrong])
        return text

    def get_device_info(self) -> str:
        """获取当前使用的设备信息"""
        if self.device == "cuda" and torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
            return f"CUDA ({gpu_name})"
        return "CPU"
