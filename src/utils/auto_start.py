"""开机自启模块 - Windows 启动文件夹管理"""

import os
import sys
import win32com.client


class AutoStartManager:
    """开机自启管理器"""

    def __init__(self, app_name: str = "语音小助手"):
        self.app_name = app_name
        self.startup_folder = self._get_startup_folder()

    def _get_startup_folder(self) -> str:
        """获取 Windows 启动文件夹路径"""
        try:
            shell = win32com.client.Dispatch("WScript.Shell")
            return shell.SpecialFolders("Startup")
        except Exception:
            # 备用方法：手动构建路径
            appdata = os.environ.get("APPDATA", "")
            return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")

    def _get_shortcut_path(self) -> str:
        """获取快捷方式完整路径"""
        return os.path.join(self.startup_folder, f"{self.app_name}.lnk")

    def _cleanup_old_shortcuts(self):
        """清理旧版本的快捷方式残留"""
        old_name = "语音蝙蝠.lnk"
        if old_name == f"{self.app_name}.lnk":
            return
        old_path = os.path.join(self.startup_folder, old_name)
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except Exception:
                pass

    def enable(self, target_exe: str = None, target_path: str = None):
        """
        启用开机自启
        在启动文件夹创建快捷方式
        """
        try:
            if target_path is None:
                # 默认使用当前脚本或可执行文件
                if getattr(sys, 'frozen', False):
                    # 打包后的 exe
                    target_path = sys.executable
                else:
                    # Python 脚本
                    target_path = os.path.join(
                        os.path.dirname(os.path.abspath(__file__)),
                        "..", "..", "main.py"
                    )
                    target_path = os.path.normpath(target_path)

            shortcut_path = self._get_shortcut_path()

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
            shortcut.save()

        except Exception as e:
            print(f"启用开机自启失败: {e}")

    def disable(self):
        """禁用开机自启 - 删除启动文件夹中的快捷方式"""
        try:
            shortcut_path = self._get_shortcut_path()
            if os.path.exists(shortcut_path):
                os.remove(shortcut_path)
        except Exception as e:
            print(f"禁用开机自启失败: {e}")

    def is_enabled(self) -> bool:
        """检查是否已启用开机自启"""
        shortcut_path = self._get_shortcut_path()
        return os.path.exists(shortcut_path)

    def update(self, enabled: bool, target_path: str = None):
        """根据配置更新开机自启状态"""
        # 每次更新时清理旧版本残留
        self._cleanup_old_shortcuts()
        if enabled:
            if not self.is_enabled():
                self.enable(target_path=target_path)
        else:
            if self.is_enabled():
                self.disable()
