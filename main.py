"""语音小助手 - 主入口（多主题+多引擎+历史）"""

import sys
import os
import threading
import time

# 确保项目根目录在路径
project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.utils.config_manager import ConfigManager
from src.utils.log_manager import LogManager
from src.utils.auto_start import AutoStartManager
from src.utils.desktop_shortcut import DesktopShortcutManager
from src.core.worker_thread import WorkerThread
from src.ui.float_window import FloatWindow
import ctypes


APP_NAME = "语音小助手"
APP_VERSION = "2.0.0"


class HotkeyManager:
    """全局快捷键管理器 - 解析 "win+z" / "ctrl+alt+r" 等组合"""

    def __init__(self, window: FloatWindow, logger, hotkey_str: str):
        self.window = window
        self.logger = logger
        self.hotkey_str = (hotkey_str or "win+z").lower()
        self._running = False
        self._thread = None
        # 解析快捷键
        self._modifiers, self._key = self._parse(self.hotkey_str)

    @staticmethod
    def _parse(s: str):
        parts = [p.strip() for p in s.replace(" ", "").split("+") if p.strip()]
        mods = set()
        key = None
        for p in parts:
            pl = p.lower()
            if pl in ("win", "super", "cmd"):
                mods.add("win")
            elif pl in ("ctrl", "control"):
                mods.add("ctrl")
            elif pl in ("alt",):
                mods.add("alt")
            elif pl in ("shift",):
                mods.add("shift")
            else:
                key = pl
        return mods, key

    def _vk_for(self, key_name: str) -> int:
        """小写键名 -> Virtual Key Code"""
        key_map = {
            "z": 0x5A, "y": 0x59, "x": 0x58, "r": 0x52, "space": 0x20,
            "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
            "a": 0x41, "b": 0x42, "c": 0x43, "d": 0x44, "e": 0x45, "f": 0x46,
            "g": 0x47, "h": 0x48, "i": 0x49, "j": 0x4A, "k": 0x4B, "l": 0x4C,
            "m": 0x4D, "n": 0x4E, "o": 0x4F, "p": 0x50, "q": 0x51, "s": 0x53,
            "t": 0x54, "u": 0x55, "v": 0x56, "w": 0x57,
        }
        return key_map.get(key_name, 0x5A)

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        self.logger.info(f"全局快捷键 {self.hotkey_str.upper()} 已注册")

    def _poll_loop(self):
        GetAsyncKeyState = ctypes.windll.user32.GetAsyncKeyState
        vk_key = self._vk_for(self._key or "z")

        # Virtual Key for modifiers
        VK_LWIN, VK_RWIN = 0x5B, 0x5C
        VK_LCTRL, VK_RCTRL = 0xA2, 0xA3
        VK_LALT, VK_RALT = 0xA4, 0xA5
        VK_LSHIFT, VK_RSHIFT = 0xA0, 0xA1

        def mod_pressed():
            if "win" in self._modifiers:
                if (GetAsyncKeyState(VK_LWIN) & 0x8000) or (GetAsyncKeyState(VK_RWIN) & 0x8000):
                    return True
            if "ctrl" in self._modifiers:
                if (GetAsyncKeyState(VK_LCTRL) & 0x8000) or (GetAsyncKeyState(VK_RCTRL) & 0x8000):
                    return True
            if "alt" in self._modifiers:
                if (GetAsyncKeyState(VK_LALT) & 0x8000) or (GetAsyncKeyState(VK_RALT) & 0x8000):
                    return True
            if "shift" in self._modifiers:
                if (GetAsyncKeyState(VK_LSHIFT) & 0x8000) or (GetAsyncKeyState(VK_RSHIFT) & 0x8000):
                    return True
            return False

        was_down = False
        while self._running:
            key_down = (GetAsyncKeyState(vk_key) & 0x8000) != 0
            if mod_pressed() and key_down:
                if not was_down:
                    was_down = True
                    self.logger.info(f"快捷键 {self.hotkey_str.upper()} 触发")
                    try:
                        self.window._root.after(0, self.window._on_hotkey_toggle)
                    except Exception:
                        pass
            else:
                was_down = False
            time.sleep(0.05)

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1)
        self.logger.info("全局快捷键已注销")


def main():
    config_path = os.path.join(project_root, "config.json")
    config = ConfigManager(config_path=config_path)

    log_dir = os.path.join(project_root, "logs")
    logger = LogManager(log_dir=log_dir, level=config.log_level)
    logger.info(f"=== {APP_NAME} v{APP_VERSION} 启动 ===")
    logger.info(f"ASR 引擎: {config.asr_engine} | 主题: {config.theme} | 快捷键: {config.hotkey}")

    auto_start_manager = AutoStartManager(APP_NAME)
    if config.auto_start:
        auto_start_manager.update(True, target_path=os.path.join(project_root, "main.py"))
    else:
        auto_start_manager.update(False)

    shortcut_manager = DesktopShortcutManager(APP_NAME)
    if not shortcut_manager.exists():
        shortcut_manager.create(target_path=os.path.join(project_root, "main.py"))
        logger.info("桌面快捷方式已创建")

    # 工作线程
    worker = WorkerThread(config, logger)

    # 悬浮窗
    window = FloatWindow(worker, config=config)

    # 给窗口添加 hotkey 切换的方法
    window._on_hotkey_toggle = window.toggle_recording

    # 启动快捷键
    hotkey = HotkeyManager(window, logger, config.hotkey)
    try:
        hotkey.start()
    except Exception as e:
        logger.warning(f"快捷键注册失败: {e}")

    logger.info(f"悬浮窗已显示，按 {config.hotkey.upper()} 开始/停止录音")
    try:
        window.show()
    except KeyboardInterrupt:
        pass
    finally:
        hotkey.stop()
        logger.info("正在关闭...")
        window.destroy()
        worker.quit()
        logger.info(f"=== {APP_NAME} 已退出 ===")


if __name__ == "__main__":
    main()
