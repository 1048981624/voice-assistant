"""键盘输出模块 - 使用 SendInput UNICODE 直接发送中文字符（不需要焦点切换、不需要剪贴板）"""

import time
import ctypes
import win32gui
import win32con


# SendInput 结构
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ki", KEYBDINPUT), ("pad", ctypes.c_ubyte * 8)]

INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002


class KeyboardTyper:
    """键盘模拟器 - 使用 SendInput UNICODE 直接发送字符"""

    def __init__(self, type_delay: float = 0.01):
        self.type_delay = type_delay

    def type_text(self, text: str, target_hwnd: int = 0) -> bool:
        """
        使用 SendInput UNICODE 直接发送字符到目标窗口。
        不需要剪贴板，不需要焦点切换。
        target_hwnd: 目标窗口句柄（用于切换焦点）
        """
        if not text or not text.strip():
            return False

        if not target_hwnd or not win32gui.IsWindow(target_hwnd):
            print(f"WARNING: 目标窗口无效: hwnd={target_hwnd}")
            return False

        try:
            # 尝试切换焦点到目标窗口
            self._switch_to_window(target_hwnd)
            time.sleep(0.2)

            # 逐字符发送（换行符替换为空格，避免误发回车）
            for ch in text:
                if ch == '\n' or ch == '\r':
                    # 换行符 → 空格（不发送回车，避免误发消息）
                    self._send_unicode_char(' ')
                elif ch == '\t':
                    self._send_unicode_char(' ')
                else:
                    self._send_unicode_char(ch)
                time.sleep(self.type_delay)

            return True

        except Exception as e:
            print(f"键盘输出失败: {e}")
            return False

    def _send_unicode_char(self, ch):
        """发送一个 Unicode 字符"""
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.ki.wVk = 0
        inp.ki.wScan = ord(ch)
        inp.ki.dwFlags = KEYEVENTF_UNICODE
        inp.ki.time = 0
        inp.ki.dwExtraInfo = None
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

        inp.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

    def _send_key(self, vk):
        """发送一个虚拟键"""
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.ki.wVk = vk
        inp.ki.wScan = 0
        inp.ki.dwFlags = 0
        inp.ki.time = 0
        inp.ki.dwExtraInfo = None
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

        inp.ki.dwFlags = KEYEVENTF_KEYUP
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

    def _switch_to_window(self, hwnd):
        """尝试切换到目标窗口"""
        try:
            ctypes.windll.user32.SwitchToThisWindow(hwnd, True)
        except Exception:
            pass