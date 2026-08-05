"""配置管理模块 - 读取和保存 config.json"""

import json
import os
from typing import Any, Optional


DEFAULT_CONFIG = {
    "ollama": {
        "base_url": "http://localhost:11434",
        "model": "qwen2.5:7b",
        "timeout": 60,
        "refiner_enabled": True
    },
    "asr": {
        "engine": "qwen3_asr",
        "model_path": "D:\\voice_bat_models\\qwen3-asr-1.7b",
        "language": "zh",
        "device": "cuda",
        "hotwords": [],
        "post_replace": {}
    },
    "audio": {
        "sample_rate": 16000,
        "channels": 1
    },
    "keyboard": {
        "type_delay_ms": 20,
        "hotkey": "win+z"
    },
    "ui": {
        "theme": "gradient",
        "alpha": 0.95,
        "auto_snap": True,
        "snap_threshold_px": 30
    },
    "history": {
        "enabled": True,
        "max_items": 50,
        "persist_path": ""
    },
    "auto_start": False,
    "log_level": "INFO"
}


class ConfigManager:
    """配置文件管理器"""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            self.config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json")
            self.config_path = os.path.normpath(self.config_path)
        else:
            self.config_path = config_path

        self.config: dict[str, Any] = {}
        self._load_or_create()

    def _load_or_create(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    self.config = json.load(f)
                self._merge_defaults()
            except (json.JSONDecodeError, IOError) as e:
                print(f"配置文件加载失败: {e}，使用默认配置")
                self.config = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
                self.save()
        else:
            self.config = json.loads(json.dumps(DEFAULT_CONFIG))
            self.save()

    def _merge_defaults(self):
        """将默认配置合并到现有配置中（不覆盖已有值）"""
        for key, default_value in DEFAULT_CONFIG.items():
            if key not in self.config:
                self.config[key] = default_value
            elif isinstance(default_value, dict) and isinstance(self.config.get(key), dict):
                for sub_key, sub_default in default_value.items():
                    if sub_key not in self.config[key]:
                        self.config[key][sub_key] = sub_default

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except IOError as e:
            print(f"配置文件保存失败: {e}")

    def get(self, *keys: str, default: Any = None) -> Any:
        value: Any = self.config
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key, default)
            else:
                return default
        return value

    def set(self, *keys, value):
        if len(keys) < 1:
            return
        target = self.config
        for key in keys[:-1]:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
            target = target[key]
        target[keys[-1]] = value
        self.save()

    # ── ASR ──────────────────────────────────────
    @property
    def asr_engine(self) -> str:
        return str(self.get("asr", "engine", default="qwen3_asr"))

    @property
    def asr_model_path(self) -> str:
        return str(self.get("asr", "model_path", default="D:\\voice_bat_models\\qwen3-asr-1.7b"))

    @property
    def asr_language(self) -> str:
        return str(self.get("asr", "language", default="zh"))

    @property
    def asr_device(self) -> str:
        return str(self.get("asr", "device", default="cuda"))

    @property
    def asr_hotwords(self) -> list:
        """ASR 热词列表（注入 context，提升人名/术语识别率）"""
        hw = self.get("asr", "hotwords", default=[])
        return list(hw) if isinstance(hw, list) else []

    @property
    def asr_post_replace(self) -> dict:
        """转写后纠错映射（兜底，如 千万→Qwen）"""
        pr = self.get("asr", "post_replace", default={})
        return dict(pr) if isinstance(pr, dict) else {}

    @property
    def asr_post_replace_regex(self) -> dict:
        """转写后纠错正则规则（带边界，防误伤中文）"""
        pr = self.get("asr", "post_replace_regex", default={})
        return dict(pr) if isinstance(pr, dict) else {}

    # ── Audio ────────────────────────────────────
    @property
    def audio_sample_rate(self) -> int:
        return int(self.get("audio", "sample_rate", default=16000))

    @property
    def audio_channels(self) -> int:
        return int(self.get("audio", "channels", default=1))

    # ── Keyboard ─────────────────────────────────
    @property
    def keyboard_type_delay(self) -> float:
        return float(self.get("keyboard", "type_delay_ms", default=20)) / 1000.0

    @property
    def hotkey(self) -> str:
        return str(self.get("keyboard", "hotkey", default="win+z")).lower()

    # ── UI ───────────────────────────────────────
    @property
    def theme(self) -> str:
        return str(self.get("ui", "theme", default="gradient"))

    @property
    def ui_alpha(self) -> float:
        return float(self.get("ui", "alpha", default=0.95))

    @property
    def auto_snap(self) -> bool:
        return bool(self.get("ui", "auto_snap", default=True))

    @property
    def snap_threshold_px(self) -> int:
        return int(self.get("ui", "snap_threshold_px", default=30))

    # ── History ─────────────────────────────────
    @property
    def history_enabled(self) -> bool:
        return bool(self.get("history", "enabled", default=True))

    @property
    def history_max_items(self) -> int:
        return int(self.get("history", "max_items", default=50))

    @property
    def history_persist_path(self) -> str:
        path = str(self.get("history", "persist_path", default=""))
        if not path:
            # 默认：%APPDATA%/VoiceAssistant/history.json
            appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
            path = os.path.join(appdata, "VoiceAssistant", "history.json")
        return path

    # ── Ollama ──────────────────────────────────
    @property
    def ollama_base_url(self) -> str:
        return str(self.get("ollama", "base_url", default="http://localhost:11434"))

    @property
    def ollama_model(self) -> str:
        return str(self.get("ollama", "model", default="qwen2.5:7b"))

    @property
    def ollama_timeout(self) -> int:
        return int(self.get("ollama", "timeout", default=60))

    @property
    def refiner_enabled(self) -> bool:
        return bool(self.get("ollama", "refiner_enabled", default=True))

    # ── Misc ─────────────────────────────────────
    @property
    def auto_start(self) -> bool:
        return bool(self.get("auto_start", default=False))

    @auto_start.setter
    def auto_start(self, value: bool):
        self.set("auto_start", value=value)

    @property
    def log_level(self) -> str:
        return str(self.get("log_level", default="INFO"))
