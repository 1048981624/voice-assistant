"""日志管理模块 - 记录操作日志"""

import logging
import os
from datetime import datetime
from pathlib import Path


class LogManager:
    """日志管理器"""

    def __init__(self, log_dir: str = None, level: str = "INFO"):
        if log_dir is None:
            self.log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "logs")
            self.log_dir = os.path.normpath(self.log_dir)
        else:
            self.log_dir = log_dir

        os.makedirs(self.log_dir, exist_ok=True)

        # 日志文件按日期命名
        log_file = os.path.join(self.log_dir, f"voice_bat_{datetime.now().strftime('%Y%m%d')}.log")

        # 配置 logger
        self.logger = logging.getLogger("VoiceBat")
        self.logger.setLevel(getattr(logging, level.upper(), logging.INFO))

        # 避免重复添加 handler
        if not self.logger.handlers:
            # 文件 handler
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setLevel(logging.DEBUG)
            file_formatter = logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S"
            )
            file_handler.setFormatter(file_formatter)
            self.logger.addHandler(file_handler)

            # 控制台 handler（仅 WARNING 及以上）
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.WARNING)
            console_formatter = logging.Formatter("[%(levelname)s] %(message)s")
            console_handler.setFormatter(console_formatter)
            self.logger.addHandler(console_handler)

    def info(self, message: str):
        """记录信息日志"""
        self.logger.info(message)

    def warning(self, message: str):
        """记录警告日志"""
        self.logger.warning(message)

    def error(self, message: str):
        """记录错误日志"""
        self.logger.error(message)

    def debug(self, message: str):
        """记录调试日志"""
        self.logger.debug(message)

    def record_operation(self, operation: str, detail: str = ""):
        """记录操作日志"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.info(f"[操作] {operation} | {detail}")

    def record_transcription(self, raw_text: str, refined_text: str = "", duration: float = 0):
        """记录转写结果"""
        self.info(f"[转写] 原文: {raw_text[:100]}{'...' if len(raw_text) > 100 else ''}")
        if refined_text:
            self.info(f"[整理] 结果: {refined_text[:100]}{'...' if len(refined_text) > 100 else ''}")
        self.info(f"[耗时] 转写+整理: {duration:.2f}秒")

    def record_error(self, stage: str, error: Exception):
        """记录异常"""
        self.error(f"[异常] 阶段: {stage} | 错误: {str(error)}")

    def cleanup_old_logs(self, days: int = 30):
        """清理超过 N 天的日志文件"""
        try:
            cutoff = datetime.now().timestamp() - (days * 86400)
            for filename in os.listdir(self.log_dir):
                if filename.startswith("voice_bat_") and filename.endswith(".log"):
                    filepath = os.path.join(self.log_dir, filename)
                    if os.path.getmtime(filepath) < cutoff:
                        os.remove(filepath)
                        self.info(f"已清理旧日志: {filename}")
        except Exception as e:
            self.warning(f"日志清理失败: {e}")
