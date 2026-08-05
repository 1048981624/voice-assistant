"""桌面快捷方式模块 - 创建桌面快捷方式"""

import os
import sys
import win32com.client


class DesktopShortcutManager:
    """桌面快捷方式管理器"""

    def __init__(self, app_name: str = "语音小助手"):
        self.app_name = app_name
        self.desktop_folder = self._get_desktop_folder()

    def _get_desktop_folder(self) -> str:
        """获取桌面文件夹路径"""
        try:
            shell = win32com.client.Dispatch("WScript.Shell")
            return shell.SpecialFolders("Desktop")
        except Exception:
            # 备用方法
            userprofile = os.environ.get("USERPROFILE", "")
            return os.path.join(userprofile, "Desktop")

    def _get_shortcut_path(self) -> str:
        """获取快捷方式完整路径"""
        return os.path.join(self.desktop_folder, f"{self.app_name}.lnk")

    def create(self, target_path: str = None, icon_path: str = None):
        """
        创建桌面快捷方式
        """
        # 清理旧版本残留（避免历史命名遗留）
        old_shortcut = os.path.join(self.desktop_folder, "语音蝙蝠.lnk")
        if os.path.exists(old_shortcut):
            try:
                os.remove(old_shortcut)
            except Exception:
                pass

        try:
            if target_path is None:
                if getattr(sys, 'frozen', False):
                    target_path = sys.executable
                else:
                    target_path = os.path.join(
                        os.path.dirname(os.path.abspath(__file__)),
                        "..", "..", "main.py"
                    )
                    target_path = os.path.normpath(target_path)

            shortcut_path = self._get_shortcut_path()

            # 如果快捷方式已存在，不重复创建
            if os.path.exists(shortcut_path):
                return

            shell = win32com.client.Dispatch("WScript.Shell")
            shortcut = shell.CreateShortCut(shortcut_path)

            # 如果是 Python 脚本，需要通过 pythonw.exe 运行
            if target_path.endswith(".py"):
                pythonw = os.path.join(sys.base_prefix, "pythonw.exe")
                if not os.path.exists(pythonw):
                    # 备选：尝试和 python.exe 同一目录
                    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                if not os.path.exists(pythonw):
                    pythonw = sys.executable  # 最后降级使用 python.exe
                shortcut.TargetPath = pythonw
                shortcut.Arguments = f'"{target_path}"'
            else:
                shortcut.TargetPath = target_path

            shortcut.WorkingDirectory = os.path.dirname(target_path)
            shortcut.Description = self.app_name

            if icon_path and os.path.exists(icon_path):
                shortcut.IconLocation = icon_path

            shortcut.save()

        except Exception as e:
            print(f"创建桌面快捷方式失败: {e}")

    def exists(self) -> bool:
        """检查快捷方式是否存在"""
        return os.path.exists(self._get_shortcut_path())

    def remove(self):
        """删除快捷方式"""
        try:
            shortcut_path = self._get_shortcut_path()
            if os.path.exists(shortcut_path):
                os.remove(shortcut_path)
        except Exception as e:
            print(f"删除快捷方式失败: {e}")
