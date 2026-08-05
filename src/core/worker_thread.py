"""后台线程协调器 - 串联录音、转写、整理、输出；支持历史+音量回调+多引擎"""

import os
import time
import threading
import win32gui
from typing import Optional, Callable

from src.core.audio_recorder import AudioRecorder
from src.core.history_manager import HistoryManager
from src.core.ollama_refiner import OllamaRefiner
from src.core.keyboard_typer import KeyboardTyper
from src.utils.log_manager import LogManager


class WorkerState:
    INITIALIZING = "initializing"
    IDLE = "idle"
    RECORDING = "recording"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


class WorkerThread:
    """后台工作线程 - 协调录音→转写→整理→输出"""

    def __init__(self, config_manager, log_manager: LogManager):
        self.config = config_manager
        self.logger = log_manager
        self._state = WorkerState.INITIALIZING
        self._lock = threading.Lock()
        self._target_hwnd = 0
        self._recording_started_at: float = 0.0  # 录音开始的 wall-clock

        # 回调
        self.on_state_changed: Optional[Callable[[str], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.on_progress: Optional[Callable[[str], None]] = None
        self.on_transcription_done: Optional[Callable[[str, str], None]] = None
        self.on_level_changed: Optional[Callable[[float], None]] = None  # 音量
        self.on_tick: Optional[Callable[[float], None]] = None  # 录音时长（秒）

        # 核心组件
        self.recorder = AudioRecorder(
            sample_rate=self.config.audio_sample_rate,
            channels=self.config.audio_channels
        )
        self.recorder.set_error_callback(self._on_recorder_error)
        self.recorder.set_level_callback(self._on_level_changed)

        self.transcriber = None
        self.refiner: Optional[OllamaRefiner] = None
        self.typer = KeyboardTyper(type_delay=self.config.keyboard_type_delay)

        # 历史
        self.history = HistoryManager(
            persist_path=self.config.history_persist_path if self.config.history_enabled else "",
            max_items=self.config.history_max_items,
            enabled=self.config.history_enabled,
        )

        # 录音时长推算线程
        self._tick_thread: Optional[threading.Thread] = None
        self._tick_running = False

        # 加载转写器
        self._init_thread = threading.Thread(target=self._initialize_components, daemon=True)
        self._init_thread.start()

    def _initialize_components(self):
        """后台初始化重型组件"""
        try:
            engine = self.config.asr_engine
            self._emit_progress(f"正在加载 ASR 引擎 ({engine})...")

            if engine == "firered_asr":
                from src.core.firered_asr_transcriber import FireRedASR2Transcriber
                self.transcriber = FireRedASR2Transcriber(
                    model_path=self.config.asr_model_path,
                    language=self.config.asr_language,
                    device=self.config.asr_device,
                )
            elif engine == "qwen3_asr":
                from src.core.qwen3_asr_transcriber import Qwen3ASRTranscriber
                self.transcriber = Qwen3ASRTranscriber(
                    model_path=self.config.asr_model_path,
                    language=self.config.asr_language,
                    device=self.config.asr_device,
                    hotwords=self.config.asr_hotwords,
                    post_replace=self.config.asr_post_replace,
                    post_replace_regex=self.config.asr_post_replace_regex,
                )
            else:
                raise ValueError(f"未知 ASR 引擎: {engine}")

            if self.transcriber:
                self.logger.info(f"{engine} 已加载 ({self.transcriber.get_device_info()})")

            self.refiner = OllamaRefiner(
                base_url=self.config.ollama_base_url,
                model=self.config.ollama_model,
                timeout=self.config.ollama_timeout
            )
            if self.refiner and self.refiner.is_available():
                self.logger.info(f"Ollama 服务可用 (模型: {self.config.ollama_model})")
            else:
                self.logger.warning("Ollama 服务不可用，将使用降级模式")

            self._emit_progress("初始化完成")
            self._set_state(WorkerState.IDLE)

        except Exception as e:
            self.logger.record_error("初始化", e)
            self._emit_error(f"初始化失败: {e}")
            self._set_state(WorkerState.IDLE)

    def _set_state(self, state: str):
        with self._lock:
            self._state = state
        if self.on_state_changed:
            self.on_state_changed(state)

    def _emit_progress(self, message: str):
        if self.on_progress:
            self.on_progress(message)

    def _emit_error(self, message: str):
        if self.on_error:
            self.on_error(message)

    def _on_level_changed(self, level: float):
        """音频电平回调（来自 recorder）"""
        if self.on_level_changed:
            try:
                self.on_level_changed(level)
            except Exception:
                pass

    def _start_tick(self):
        """开启录音时长推算线程"""
        self._tick_running = True
        self._recording_started_at = time.time()
        self._tick_thread = threading.Thread(target=self._tick_loop, daemon=True)
        self._tick_thread.start()

    def _stop_tick(self):
        self._tick_running = False

    def _tick_loop(self):
        while self._tick_running:
            elapsed = time.time() - self._recording_started_at
            if self.on_tick:
                try:
                    self.on_tick(elapsed)
                except Exception:
                    pass
            time.sleep(0.1)

    def start_recording(self, target_hwnd: int = 0):
        """开始录音"""
        with self._lock:
            if self._state != WorkerState.IDLE:
                return
            self._state = WorkerState.RECORDING
            self._target_hwnd = target_hwnd

        self._emit_state(WorkerState.RECORDING)
        self.logger.record_operation("开始录音", "")
        self.logger.info(f"目标窗口句柄: {self._target_hwnd} ({win32gui.GetWindowText(self._target_hwnd) if self._target_hwnd else 'N/A'})")

        success = self.recorder.start()
        if success:
            self._start_tick()
        else:
            self._set_state(WorkerState.IDLE)

    def stop_recording(self):
        """停止录音并触发后续流程"""
        with self._lock:
            if self._state != WorkerState.RECORDING:
                return

        self._stop_tick()
        self.logger.record_operation("停止录音", "")

        audio_path = self.recorder.stop()
        if not audio_path or not os.path.exists(audio_path):
            self._emit_error("录音文件未生成")
            self._set_state(WorkerState.IDLE)
            return

        self._set_state(WorkerState.PROCESSING)

        process_thread = threading.Thread(target=self._process_audio, args=(audio_path,), daemon=True)
        process_thread.start()

    def abort_recording(self):
        """放弃录音"""
        with self._lock:
            if self._state != WorkerState.RECORDING:
                return

        self._stop_tick()
        self.logger.record_operation("放弃录音", "用户取消")

        audio_path = self.recorder.stop()
        self._cleanup_and_reset(audio_path)
        self._set_state(WorkerState.IDLE)
        self.logger.info("用户取消录音，临时文件已删除")

    def _process_audio(self, audio_path: str):
        """处理音频：转写 → 输出（整理异步、不阻塞）"""
        start_time = time.time()
        raw_text = ""

        if not self.transcriber:
            self._emit_error("语音模型未初始化，请等待启动完成")
            self._cleanup_and_reset(audio_path)
            return

        try:
            self._emit_progress("正在转写语音...")
            self.logger.info("开始 ASR 转写...")
            raw_text = self.transcriber.transcribe(audio_path)
            self.logger.info(f"转写完成: {raw_text[:50]}...")

            if not raw_text.strip():
                self._emit_progress("未检测到语音内容")
                self._cleanup_and_reset(audio_path)
                self._set_state(WorkerState.IDLE)
                return

            # 立即用原文输出（不阻塞 UI）
            self._emit_progress("正在输出文本...")
            with self._lock:
                target_hwnd = self._target_hwnd
            output_success = self.typer.type_text(raw_text, target_hwnd=target_hwnd)
            if output_success:
                self.logger.info("键盘输出完成")
            else:
                self.logger.warning("键盘输出失败（可能无活动窗口）")

            duration = time.time() - start_time
            self.logger.record_transcription(raw_text, raw_text, duration)

            # 写入历史（初版用 raw_text）
            self.history.add(raw_text, raw_text, duration=duration)

            if self.on_transcription_done:
                self.on_transcription_done(raw_text, raw_text)

            # 进入完成态（不等 Ollama）
            self._set_state(WorkerState.COMPLETED)
            self._cleanup_and_reset(audio_path)

            # 如果需要整理，**异步**跑（短超时 10s，不阻塞 UI）
            if self.config.refiner_enabled and self.refiner and self.refiner.is_available():
                self._schedule_refiner(raw_text, duration)

        except Exception as e:
            self.logger.record_error("音频处理", e)
            self._emit_error(f"处理失败: {e}")
            self._cleanup_and_reset(audio_path)
            self._set_state(WorkerState.ERROR)

    def _schedule_refiner(self, raw_text: str, duration: float):
        """异步跑 Ollama 整理；超时 10s 直接放弃"""
        def _run():
            try:
                self.logger.info("异步整理开始...")
                refined = self.refiner.refine(raw_text, timeout=10)
                if refined and refined != raw_text:
                    self.logger.info(f"整理完成: {refined[:50]}...")
                    # 更新历史首条（最新）记录的 refined
                    items = self.history.list(limit=1)
                    if items and items[0].get("raw") == raw_text:
                        # 重新保存（HistoryManager 没有 update——建个简单 patch）
                        try:
                            import json, os
                            path = self.config.history_persist_path
                            if path and os.path.exists(path):
                                with open(path, "r", encoding="utf-8") as f:
                                    all_items = json.load(f)
                                if all_items and all_items[0].get("raw") == raw_text:
                                    all_items[0]["refined"] = refined
                                    with open(path, "w", encoding="utf-8") as f:
                                        json.dump(all_items, f, ensure_ascii=False, indent=2)
                        except Exception:
                            pass
                else:
                    self.logger.info("整理未返回结果或与原文一致")
            except Exception as e:
                self.logger.warning(f"异步整理失败: {e}")
        threading.Thread(target=_run, daemon=True).start()

    def _cleanup_and_reset(self, audio_path: str):
        AudioRecorder.cleanup_temp_file(audio_path)

    def reset_to_idle(self):
        self._set_state(WorkerState.IDLE)

    def _on_recorder_error(self, error_msg: str):
        self.logger.warning(f"录音异常: {error_msg}")
        self._set_state(WorkerState.IDLE)

    def _emit_state(self, state: str):
        if self.on_state_changed:
            self.on_state_changed(state)

    @property
    def current_state(self) -> str:
        with self._lock:
            return self._state

    @property
    def current_level(self) -> float:
        return self.recorder.get_latest_level()

    def quit(self):
        self._stop_tick()
        try:
            self.recorder.stop()
        except Exception:
            pass
