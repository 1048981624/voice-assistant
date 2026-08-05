"""录音模块 - 使用 sounddevice 录制音频 + 实时音量回调"""

import os
import wave
import tempfile
from typing import Optional, Callable
import numpy as np
import sounddevice as sd


class AudioRecorder:
    """音频录音机"""

    def __init__(self, sample_rate: int = 16000, channels: int = 1):
        self.sample_rate = sample_rate
        self.channels = channels
        self.is_recording = False
        self.frames: list[bytes] = []
        self.stream: Optional[sd.InputStream] = None
        self.output_path: Optional[str] = None
        self._error_callback: Optional[Callable[[str], None]] = None
        self._level_callback: Optional[Callable[[float], None]] = None
        self._latest_level: float = 0.0  # 0.0 ~ 1.0

    def set_error_callback(self, callback):
        self._error_callback = callback

    def set_level_callback(self, callback):
        """设置实时音量回调，参数为 0.0~1.0 的电平值"""
        self._level_callback = callback

    def get_latest_level(self) -> float:
        """获取最新一帧的音量电平（0.0~1.0）"""
        return self._latest_level

    def start(self, output_path: Optional[str] = None) -> bool:
        try:
            sd.check_input_settings(device=None, samplerate=self.sample_rate, channels=self.channels)
        except Exception as e:
            if self._error_callback:
                self._error_callback(f"麦克风不可用: {e}")
            return False

        try:
            if output_path is None:
                temp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "temp")
                temp_dir = os.path.normpath(temp_dir)
                os.makedirs(temp_dir, exist_ok=True)
                output_path = os.path.join(temp_dir, "recording_temp.wav")

            self.output_path = output_path
            self.frames = []
            self.is_recording = True
            self._latest_level = 0.0

            self.stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype='int16',
                callback=self._audio_callback,
                blocksize=1024  # 较小块以便更好地响应电平
            )
            self.stream.start()
            return True

        except Exception as e:
            self.is_recording = False
            if self._error_callback:
                self._error_callback(f"录音启动失败: {e}")
            return False

    def stop(self) -> str:
        if not self.is_recording:
            return ""

        self.is_recording = False
        self._latest_level = 0.0

        try:
            if self.stream:
                self.stream.stop()
                self.stream.close()
                self.stream = None

            if self.frames and self.output_path:
                with wave.open(self.output_path, 'wb') as wf:
                    wf.setnchannels(self.channels)
                    wf.setsampwidth(2)
                    wf.setframerate(self.sample_rate)
                    wf.writeframes(b''.join(self.frames))

            return self.output_path or ""

        except Exception as e:
            if self._error_callback:
                self._error_callback(f"录音停止失败: {e}")
            return ""

    def _audio_callback(self, indata, frames_count, time_info, status):
        if self.is_recording:
            self.frames.append(indata.copy().tobytes())
            # 计算 RMS 音量，归一化到 0~1
            # int16 范围 -32768~32767，RMS 后除以 32768，再做对数压缩
            rms = float(np.sqrt(np.mean(indata.astype(np.float64) ** 2)))
            normalized = rms / 32768.0
            # 对数压缩使人声差异更明显
            if normalized > 0:
                level = min(1.0, (np.log1p(normalized * 9) / np.log1p(9)))
            else:
                level = 0.0
            self._latest_level = level
            if self._level_callback:
                try:
                    self._level_callback(level)
                except Exception:
                    pass

    @staticmethod
    def cleanup_temp_file(file_path: str):
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
        except Exception:
            pass
