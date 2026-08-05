"""转写历史管理模块 - 滚动 N 条记录，JSON 持久化"""

import json
import os
import time
from threading import Lock
from typing import Optional


class HistoryManager:
    """转写历史管理器（线程安全）"""

    def __init__(self, persist_path: str = "", max_items: int = 50, enabled: bool = True):
        self.enabled = enabled
        self.max_items = max_items
        self.persist_path = persist_path
        self._items: list[dict] = []
        self._lock = Lock()
        if self.enabled:
            self._load()

    def _load(self):
        """从磁盘加载历史"""
        if not self.persist_path or not os.path.exists(self.persist_path):
            return
        try:
            with open(self.persist_path, "r", encoding="utf-8") as f:
                self._items = json.load(f)
        except Exception:
            self._items = []

    def _save(self):
        """持久化到磁盘"""
        if not self.enabled or not self.persist_path:
            return
        try:
            os.makedirs(os.path.dirname(self.persist_path), exist_ok=True)
            with open(self.persist_path, "w", encoding="utf-8") as f:
                json.dump(self._items, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def add(self, raw_text: str, refined_text: str = "", duration: float = 0.0):
        """添加一条历史记录"""
        if not self.enabled:
            return
        with self._lock:
            item = {
                "timestamp": time.time(),
                "time_str": time.strftime("%Y-%m-%d %H:%M:%S"),
                "raw": raw_text,
                "refined": refined_text,
                "duration": round(duration, 2),
            }
            self._items.insert(0, item)
            if len(self._items) > self.max_items:
                self._items = self._items[:self.max_items]
            self._save()

    def list(self, limit: int = 50) -> list[dict]:
        """获取最近 N 条"""
        with self._lock:
            return list(self._items[:limit])

    def clear(self):
        """清空历史"""
        with self._lock:
            self._items = []
            self._save()

    def count(self) -> int:
        with self._lock:
            return len(self._items)
