"""悬浮窗 UI - 真正的圆角药丸（透明窗口 + Canvas 绘制）

技术关键:
- 窗口设为 transparentcolor（指定颜色全透明）
- Canvas 背景设为 transparent
- 主动绘制圆角矩形（不是矩形）
- 这样圆角外的区域是真的透明，不是 Win32 切边的近似
"""

import os
import sys
import ctypes
import threading
import tkinter as tk
import winsound
import win32gui

# ── 尺寸与节奏 ──────────────────────────────────────────────
WIN_W = 240
WIN_H = 72
RADIUS = 14  # 圆角矩形（不是半圆/胶囊）

# 透明色（窗口中此颜色完全透明）
TRANSPARENT_COLOR = "#ff00ff"

# 状态
S_INIT = "initializing"
S_IDLE = "idle"
S_REC = "recording"
S_PROC = "processing"
S_DONE = "completed"
S_ERR = "error"

# 主题 - 颜色更柔和，避免方形硬边
THEMES = {
    "gradient": {
        "label": "🟣 渐变活力",
        "bg_colors": ("#6366f1", "#8b5cf6", "#d946ef"),
        "bg_type": "gradient",
        "pill_stroke": "#5b21b6",  # 描边让药丸更立体
        "pill_stroke_w": 1,
        "title_color": "#ffffff",
        "sub_color": "#ede9fe",
        "dot_idle": "#a7f3d0",
        "dot_rec": "#fecaca",
        "dot_proc": "#fde68a",
        "dot_done": "#ffffff",
        "dot_err": "#fbbf24",
        "bars_gradient": ("#ffffff", "#f0abfc"),
        "hotkey_bg": "#5b21b6",
        "hotkey_fg": "#ffffff",
        "exit_color": "#ffffff",
        "exit_bg": "#5b21b6",
    },
    "dark": {
        "label": "🌑 深色磨砂",
        "bg_colors": ("#3f3f46", "#27272a"),
        "bg_type": "gradient",
        "pill_stroke": "#52525b",
        "pill_stroke_w": 1,
        "title_color": "#fafafa",
        "sub_color": "#a1a1aa",
        "dot_idle": "#34a853",
        "dot_rec": "#ea4335",
        "dot_proc": "#fbbc05",
        "dot_done": "#34a853",
        "dot_err": "#f59e0b",
        "bars_gradient": ("#4ade80", "#22c55e"),
        "hotkey_bg": "#52525b",
        "hotkey_fg": "#e4e4e7",
        "exit_color": "#a1a1aa",
        "exit_bg": "#52525b",
    },
    "light": {
        "label": "☀️ 浅色亮底",
        "bg_colors": ("#ffffff", "#fafafa"),
        "bg_type": "solid",
        "pill_stroke": "#e5e7eb",
        "pill_stroke_w": 1,
        "title_color": "#18181b",
        "sub_color": "#71717a",
        "dot_idle": "#16a34a",
        "dot_rec": "#dc2626",
        "dot_proc": "#d97706",
        "dot_done": "#16a34a",
        "dot_err": "#d97706",
        "bars_gradient": ("#22c55e", "#16a34a"),
        "hotkey_bg": "#f4f4f5",
        "hotkey_fg": "#52525b",
        "exit_color": "#71717a",
        "exit_bg": "#f4f4f5",
    },
    "minimal": {
        "label": "⚫ 极简黑白",
        "bg_colors": ("#0a0a0a", "#0a0a0a"),
        "bg_type": "solid",
        "pill_stroke": "#262626",
        "pill_stroke_w": 1,
        "title_color": "#ffffff",
        "sub_color": "#a3a3a3",
        "dot_idle": "#ffffff",
        "dot_rec": "#ff2d2d",
        "dot_proc": "#ffb800",
        "dot_done": "#ffffff",
        "dot_err": "#ffb800",
        "bars_gradient": ("#ffffff", "#ffffff"),
        "hotkey_bg": "#ffffff",
        "hotkey_fg": "#0a0a0a",
        "exit_color": "#ffffff",
        "exit_bg": "#262626",
    },
}


# ── 颜色辅助 ──────────────────────────────────────────────
def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _parse_color(c):
    if c.startswith("#"):
        return _hex_to_rgb(c)
    return (255, 255, 255)


class FloatWindow:
    """药丸形悬浮窗 - 240×72 圆角=36（半圆）"""

    def __init__(self, worker=None, config=None):
        self.worker = worker
        self.config = config
        self._state = S_INIT
        self._theme = (config.theme if config else "gradient")
        self._root = None
        self._canvas = None
        self._completed_timer = None

        # 录音
        self._elapsed = 0.0
        self._level = 0.0
        self._drag = {"start_x": 0, "start_y": 0, "x": 0, "y": 0, "dragged": False, "moved": False}
        self._close_hover = False

        # 定时置顶
        self._topmost_job = None
        self._hwnd = None

        self._create_window()

        if self.worker:
            self.worker.on_state_changed = self.set_state
            self.worker.on_level_changed = self._on_level
            self.worker.on_tick = self._on_tick
            self.worker.on_error = self._on_error
            self.worker.on_transcription_done = self._on_transcription_done

        self._schedule_topmost()

    # ── 窗口创建 ─────────────────────────────────────────
    def _create_window(self):
        self._root = tk.Tk()
        self._root.title("语音小助手")
        self._root.geometry(f"{WIN_W}x{WIN_H}")
        self._root.resizable(False, False)
        self._root.attributes("-topmost", True)
        self._root.overrideredirect(True)
        # alpha=1.0 + SetWindowRgn 切圆角（实测稳定方案）
        self._root.attributes("-alpha", 1.0)

        # 默认位置：右下角
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()
        self._root.geometry(f"{WIN_W}x{WIN_H}+{sw-WIN_W-20}+{sh-WIN_H-80}")

        # Canvas 背景 = 主题色（铺满整个窗口，靠 Win32 切圆角）
        self._canvas = tk.Canvas(self._root, width=WIN_W, height=WIN_H,
                                  highlightthickness=0, bg=TRANSPARENT_COLOR)
        self._canvas.pack()

        # 圆角切边 - 在窗口创建后立即同步
        self._root.update_idletasks()
        self._apply_round_region()

        # 事件
        self._canvas.bind("<Button-1>", self._on_press)
        self._canvas.bind("<B1-Motion>", self._on_drag)
        self._canvas.bind("<ButtonRelease-1>", self._on_release)
        self._canvas.bind("<Motion>", self._on_motion)
        self._canvas.bind("<Button-3>", self._show_context_menu)
        self._canvas.bind("<Double-Button-1>", self._on_double_click)

        # 阴影投影（可选 - tk 没原生 shadow，但用第二层稍大半透明圆角矩形模拟）
        self._root.update_idletasks()
        self._hwnd = ctypes.windll.user32.GetParent(self._root.winfo_id())
        self._apply_toolwindow_style()

        self._draw(S_INIT)

    def _apply_toolwindow_style(self):
        try:
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_TOPMOST = 0x00000008
            WS_EX_NOACTIVATE = 0x08000000
            ex_style = WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE
            ctypes.windll.user32.SetWindowLongW(self._hwnd, GWL_EXSTYLE, ex_style)
        except Exception:
            pass

    def _schedule_topmost(self):
        try:
            if self._hwnd:
                HWND_TOPMOST = -1
                SWP_NOMOVE = 0x0002
                SWP_NOSIZE = 0x0001
                SWP_NOACTIVATE = 0x0010
                ctypes.windll.user32.SetWindowPos(
                    self._hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
                )
        except Exception:
            pass
        self._topmost_job = self._root.after(600, self._schedule_topmost)

    # ── 主题 ─────────────────────────────────────────────
    def _current_theme(self) -> dict:
        return THEMES.get(self._theme, THEMES["gradient"])

    def set_theme(self, theme: str):
        if theme in THEMES and theme != self._theme:
            self._theme = theme
            if self.config:
                self.config.set("ui", "theme", value=theme)
            self._draw(self._state)

    # ── 圆角矩形绘制 ─────────────────────────────────────
    def _rounded_rect(self, x1, y1, x2, y2, r, **kwargs):
        """画圆角矩形（药丸）。Tk Canvas 没原生 API，用 4 个 arc + 矩形拼。"""
        c = self._canvas
        opts = kwargs
        # 上下矩形
        c.create_rectangle(x1 + r, y1, x2 - r, y2, **opts)
        # 中间矩形
        c.create_rectangle(x1, y1 + r, x2, y2 - r, **opts)
        # 4 个圆角
        c.create_arc(x1, y1, x1 + 2*r, y1 + 2*r, start=90, extent=90, **opts)
        c.create_arc(x2 - 2*r, y1, x2, y1 + 2*r, start=0, extent=90, **opts)
        c.create_arc(x1, y2 - 2*r, x1 + 2*r, y2, start=180, extent=90, **opts)
        c.create_arc(x2 - 2*r, y2 - 2*r, x2, y2, start=270, extent=90, **opts)

    # ── 主绘制 ───────────────────────────────────────────
    def _draw(self, state: str):
        c = self._canvas
        c.delete("all")
        theme = self._current_theme()

        # 药丸主体（矩形即可，圆角由 Win32 切）
        self._draw_pill(theme)

        # 状态内容
        if state == S_REC:
            self._draw_recording(theme)
        elif state == S_PROC:
            self._draw_processing(theme)
        elif state == S_DONE:
            self._draw_completed(theme)
        elif state == S_ERR:
            self._draw_error(theme)
        else:
            self._draw_idle(theme)

        # 处理中：旋转转圈（替代状态灯）
        if state == S_PROC:
            self._draw_spinner(theme)
        else:
            # 状态灯（idle/recording/done/error 全部显示）
            self._draw_status_dot(state, theme)

        # 关闭按钮
        self._draw_close(theme)

    def _draw_pill(self, theme):
        """画药丸主体。圆角由 Win32 切，Canvas 只要铺满矩形 + 渐变。"""
        bg = theme["bg_colors"]

        if theme["bg_type"] == "solid":
            # 直接设 canvas 背景 + 边框
            self._canvas["bg"] = bg[0]
            stroke = theme.get("pill_stroke")
            if stroke and theme.get("pill_stroke_w"):
                self._canvas.config(highlightthickness=theme["pill_stroke_w"], highlightbackground=stroke)
            else:
                self._canvas.config(highlightthickness=0)
        else:
            # 渐变：用 24 层矩形叠加（每层 1px 高度，从下到上递进插值）
            c1 = _parse_color(bg[0])
            c2 = _parse_color(bg[1])
            steps = 30
            self._canvas["bg"] = bg[0]
            for i in range(steps):
                t = i / (steps - 1)
                r = int(c1[0] * (1 - t) + c2[0] * t)
                g = int(c1[1] * (1 - t) + c2[1] * t)
                b = int(c1[2] * (1 - t) + c2[2] * t)
                color = f"#{r:02x}{g:02x}{b:02x}"
                # 用画圆角矩形贴一层（inset=0，外形由 Win32 覆盖）
                y0 = int(i * WIN_H / steps)
                y1 = int((i + 1) * WIN_H / steps) + 1
                self._canvas.create_rectangle(0, y0, WIN_W, y1, fill=color, outline="")

    def _apply_round_region(self):
        """用 Win32 切窗口圆角"""
        try:
            hwnd = ctypes.windll.user32.GetParent(self._root.winfo_id())
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, WIN_W + 1, WIN_H + 1, RADIUS * 2, RADIUS * 2)
            ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
        except Exception:
            pass

    def _draw_close(self, theme):
        color = theme["exit_color"]
        bg = theme["exit_bg"]
        if self._close_hover:
            color = "#ef4444"
        c = self._canvas
        # 接近药丸右端（圆形关闭按钮）
        cx = WIN_W - 16
        cy = 16
        c.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, fill=bg, outline="")
        c.create_text(cx, cy, text="×", fill=color, font=("Microsoft YaHei", 10, "bold"), anchor="center")

    def _draw_status_dot(self, state, theme):
        """圆角药丸（小圆角矩形）状态灯"""
        if state == S_IDLE:
            color = theme["dot_idle"]
        elif state == S_INIT:
            color = "#808080"
        elif state == S_DONE:
            color = theme["dot_done"]
        elif state == S_ERR:
            color = theme["dot_err"]
        else:
            color = theme["dot_idle"]

        c = self._canvas
        # 圆形小灯（半径 5）
        cx, cy, r = 22, WIN_H // 2, 5
        if self._theme == "minimal":
            # 极简风：圆角矩形小灯
            c.create_rectangle(cx - 4, cy - 4, cx + 4, cy + 4, fill=color, outline="")
        else:
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")

    def _draw_spinner(self, theme):
        """8 段弧线转圈"""
        c = self._canvas
        cx, cy = 22, WIN_H // 2
        r = 7
        angle = getattr(self, "_spinner_angle", 0)
        for i in range(8):
            seg = (i + angle) % 8
            start = seg * 45
            shade = 80 + (seg / 8.0) * 175
            color = "#ffffff" if theme["bg_type"] == "gradient" else theme.get("dot_proc", "#fbbc05")
            c.create_arc(cx - r, cy - r, cx + r, cy + r,
                         start=start, extent=30, outline=color,
                         width=2, style="arc")

    def _draw_idle(self, theme):
        c = self._canvas
        c.create_text(38, 24, text="语音小助手", anchor="w",
                      fill=theme["title_color"], font=("Microsoft YaHei", 11, "bold"))
        c.create_text(38, 46, text=f"💤 {self.config.hotkey.upper() if self.config else 'WIN+Z'} 开始",
                      anchor="w", fill=theme["sub_color"], font=("Microsoft YaHei", 9))

    def _draw_recording(self, theme):
        c = self._canvas
        c.create_text(38, 24, text="🎤 录音中", anchor="w",
                      fill=theme["title_color"], font=("Microsoft YaHei", 11, "bold"))
        ts = f"{int(self._elapsed // 60):02d}:{int(self._elapsed % 60):02d}"
        c.create_text(38, 46, text=ts, anchor="w", fill=theme["sub_color"],
                      font=("Consolas", 10, "bold"))
        self._draw_level_bars(theme)

    def _draw_processing(self, theme):
        c = self._canvas
        c.create_text(38, 24, text="⚙ 正在识别", anchor="w",
                      fill=theme["title_color"], font=("Microsoft YaHei", 11, "bold"))
        c.create_text(38, 46, text="AI 处理中…", anchor="w",
                      fill=theme["sub_color"], font=("Microsoft YaHei", 9))

    def _draw_completed(self, theme):
        c = self._canvas
        c.create_text(38, 24, text="✓ 已输出", anchor="w",
                      fill=theme["title_color"], font=("Microsoft YaHei", 11, "bold"))
        c.create_text(38, 46, text="1 秒后恢复", anchor="w",
                      fill=theme["sub_color"], font=("Microsoft YaHei", 9))

    def _draw_error(self, theme):
        c = self._canvas
        c.create_text(38, 24, text="⚠ 出错", anchor="w",
                      fill=theme["title_color"], font=("Microsoft YaHei", 11, "bold"))
        c.create_text(38, 46, text="点击重试", anchor="w",
                      fill=theme["sub_color"], font=("Microsoft YaHei", 9))

    def _draw_level_bars(self, theme):
        """8 根音量电平条（圆角）"""
        c = self._canvas
        n = 8
        bar_w = 3
        gap = 2
        max_h = 28
        cy = WIN_H // 2
        start_x = 122

        g1, g2 = _parse_color(theme["bars_gradient"][0]), _parse_color(theme["bars_gradient"][1])

        for i in range(n):
            x = start_x + i * (bar_w + gap)
            seed = 0.5 + 0.5 * (i / max(1, n - 1))
            amp = self._level * (0.5 + 0.5 * seed)
            h = int(4 + amp * (max_h - 4))
            y0 = cy - h // 2
            y1 = cy + h // 2
            t = i / max(1, n - 1)
            r = int(g1[0] * (1 - t) + g2[0] * t)
            g = int(g1[1] * (1 - t) + g2[1] * t)
            b = int(g1[2] * (1 - t) + g2[2] * t)
            color = f"#{r:02x}{g:02x}{b:02x}"
            # 圆角小矩形（radius=2 让电平条也是圆润的）
            c.create_rectangle(x, y0, x + bar_w, y1, fill=color, outline="")

    # ── 状态管理 ─────────────────────────────────────────
    def set_state(self, state: str):
        if self._root:
            self._root.after(0, self._set_state_ui, state)

    def _set_state_ui(self, state: str):
        prev = self._state
        self._state = state
        self._draw(state)

        if state == S_DONE:
            self._play_sound_done()
            if self._completed_timer:
                self._completed_timer.cancel()
            self._completed_timer = threading.Timer(1.0, self._reset_to_idle)
            self._completed_timer.start()
        elif state == S_REC:
            self._play_sound_start()

    def _reset_to_idle(self):
        if self.worker:
            self.worker.reset_to_idle()

    # ── 回调 ─────────────────────────────────────────────
    def _on_level(self, level: float):
        if self._root:
            self._root.after(0, self._apply_level, level)

    def _apply_level(self, level: float):
        self._level = level
        if self._state == S_REC:
            self._draw(S_REC)

    def _on_tick(self, elapsed: float):
        if self._root:
            self._root.after(0, self._apply_tick, elapsed)

    def _apply_tick(self, elapsed: float):
        self._elapsed = elapsed
        if self._state == S_REC:
            self._draw(S_REC)

    def _on_error(self, msg: str):
        if self._root:
            self._root.after(0, self._show_error_toast, msg)

    def _show_error_toast(self, msg: str):
        self._state = S_ERR
        self._draw(S_ERR)
        if self._completed_timer:
            self._completed_timer.cancel()
        self._completed_timer = threading.Timer(3.0, self._reset_to_idle)
        self._completed_timer.start()

    def _on_transcription_done(self, raw, refined):
        pass

    # ── 提示音 ───────────────────────────────────────────
    def _play_sound_start(self):
        try:
            winsound.Beep(800, 80)
        except Exception:
            sys.stdout.write("\a"); sys.stdout.flush()

    def _play_sound_done(self):
        try:
            winsound.Beep(1320, 60)
            winsound.Beep(1100, 60)
        except Exception:
            sys.stdout.write("\a"); sys.stdout.flush()

    # ── 鼠标事件 ────────────────────────────────────────
    def _on_press(self, event):
        self._drag["start_x"] = event.x_root
        self._drag["start_y"] = event.y_root
        self._drag["x"] = event.x_root - self._root.winfo_x()
        self._drag["y"] = event.y_root - self._root.winfo_y()
        self._drag["dragged"] = False
        self._drag["moved"] = False

    def _on_drag(self, event):
        dx = abs(event.x_root - self._drag["start_x"])
        dy = abs(event.y_root - self._drag["start_y"])
        if dx > 4 or dy > 4:
            self._drag["dragged"] = True
        x = event.x_root - self._drag["x"]
        y = event.y_root - self._drag["y"]
        self._root.geometry(f"+{x}+{y}")
        self._drag["moved"] = True

    def _on_release(self, event):
        if self._drag["dragged"]:
            if self.config and self.config.auto_snap:
                self._snap_to_edge()
            return

        x, y = event.x, event.y
        # 关闭按钮
        cx, cy = WIN_W - 16, 16
        if (x - cx) ** 2 + (y - cy) ** 2 <= 64:
            self._quit_app()
            return

        if self._state == S_IDLE and self.worker:
            target_hwnd = win32gui.GetForegroundWindow()
            self.worker.start_recording(target_hwnd=target_hwnd)
        elif self._state == S_REC and self.worker:
            self.worker.stop_recording()
        elif self._state == S_ERR:
            self._reset_to_idle()

    def _on_motion(self, event):
        old = self._close_hover
        cx, cy = WIN_W - 16, 16
        self._close_hover = (event.x - cx) ** 2 + (event.y - cy) ** 2 <= 64
        if old != self._close_hover:
            self._draw(self._state)

    def _on_double_click(self, event):
        if self._state == S_IDLE and self.worker:
            target_hwnd = win32gui.GetForegroundWindow()
            self.worker.start_recording(target_hwnd=target_hwnd)

    def toggle_recording(self):
        if self._state == S_IDLE and self.worker:
            target_hwnd = win32gui.GetForegroundWindow()
            self.worker.start_recording(target_hwnd=target_hwnd)
        elif self._state == S_REC and self.worker:
            self.worker.stop_recording()

    # ── 边缘吸附 ─────────────────────────────────────────
    def _snap_to_edge(self):
        try:
            x = self._root.winfo_x()
            y = self._root.winfo_y()
            sw = self._root.winfo_screenwidth()
            sh = self._root.winfo_screenheight()
            thr = self.config.snap_threshold_px if self.config else 30

            if x < thr:
                x = 0
            elif x + WIN_W > sw - thr:
                x = sw - WIN_W
            if y < thr:
                y = 0
            elif y + WIN_H > sh - thr:
                y = sh - WIN_H
            self._root.geometry(f"+{x}+{y}")
        except Exception:
            pass

    # ── 右键菜单 ─────────────────────────────────────────
    def _show_context_menu(self, event):
        if not self.worker:
            return

        menu = tk.Menu(self._root, tearoff=0,
                       bg="#2A2A2A", fg="white",
                       activebackground="#444",
                       activeforeground="white",
                       font=("Microsoft YaHei", 9))

        # 智能整理（默认关闭，避免卡顿）
        refiner_var = tk.BooleanVar(master=self._root, value=False)
        def toggle_refiner():
            if self.config:
                self.config.set("ollama", "refiner_enabled", value=refiner_var.get())
        menu.add_checkbutton(label="智能整理 (Ollama, 慢)", variable=refiner_var, command=toggle_refiner)

        # 主题
        theme_menu = tk.Menu(menu, tearoff=0, bg="#2A2A2A", fg="white",
                             activebackground="#444", activeforeground="white",
                             font=("Microsoft YaHei", 9))
        for key, t in THEMES.items():
            label = t["label"] + (" ✓" if key == self._theme else "")
            theme_menu.add_command(label=label, command=lambda k=key: self.set_theme(k))
        menu.add_cascade(label="主题", menu=theme_menu)

        menu.add_separator()

        menu.add_command(label="📋 转写历史", command=self._show_history)
        menu.add_command(label="🗑 清空历史", command=self._clear_history)

        menu.add_separator()
        menu.add_command(label="退出程序", command=self._quit_app)

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _show_history(self):
        if not self.worker:
            return
        items = self.worker.history.list(limit=50)
        HistoryWindow(self._root, items, lambda: self.worker.history.list(limit=50))

    def _clear_history(self):
        if self.worker:
            self.worker.history.clear()

    def _quit_app(self):
        if self._topmost_job:
            try:
                self._root.after_cancel(self._topmost_job)
            except Exception:
                pass
        if self._completed_timer:
            self._completed_timer.cancel()
        if self.worker:
            try:
                self.worker.quit()
            except Exception:
                pass
        self.destroy()

    def show(self):
        self._root.mainloop()

    def destroy(self):
        try:
            self._root.quit()
            self._root.destroy()
        except Exception:
            pass


class HistoryWindow:
    """转写历史窗口（圆角设计）"""

    def __init__(self, parent, items, refresh_fn):
        self.refresh_fn = refresh_fn
        self.win = tk.Toplevel(parent)
        self.win.title("转写历史")
        self.win.geometry("520x460")
        self.win.configure(bg="#111827")
        self.win.attributes("-topmost", True)

        header = tk.Frame(self.win, bg="#1f2937", height=44)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="📋 转写历史", bg="#1f2937", fg="#f3f4f6",
                 font=("Microsoft YaHei", 11, "bold")).pack(side="left", padx=14, pady=10)
        tk.Button(header, text="刷新", command=self._do_refresh,
                  bg="#374151", fg="#f3f4f6", relief="flat",
                  font=("Microsoft YaHei", 9), padx=12).pack(side="right", padx=8, pady=8)
        tk.Button(header, text="关闭", command=self.win.destroy,
                  bg="#374151", fg="#f3f4f6", relief="flat",
                  font=("Microsoft YaHei", 9), padx=12).pack(side="right", padx=4, pady=8)

        container = tk.Frame(self.win, bg="#111827")
        container.pack(fill="both", expand=True, padx=10, pady=10)

        self.canvas = tk.Canvas(container, bg="#111827", highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg="#111827")

        self.list_frame.bind("<Configure>",
                             lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self._render_items(items)

    def _render_items(self, items):
        for w in self.list_frame.winfo_children():
            w.destroy()

        if not items:
            tk.Label(self.list_frame, text="（暂无历史）", bg="#111827", fg="#6b7280",
                     font=("Microsoft YaHei", 10)).pack(pady=40)
            return

        for i, item in enumerate(items):
            self._render_item(i, item)

    def _render_item(self, idx, item):
        row = tk.Frame(self.list_frame, bg="#1f2937", highlightbackground="#374151",
                        highlightthickness=1)
        row.pack(fill="x", pady=4, padx=2)

        head = tk.Frame(row, bg="#1f2937")
        head.pack(fill="x", padx=10, pady=(6, 2))
        tk.Label(head, text=item.get("time_str", ""), bg="#1f2937", fg="#9ca3af",
                 font=("Consolas", 8)).pack(side="left")
        tk.Label(head, text=f"{item.get('duration', 0):.2f}s", bg="#1f2937", fg="#9ca3af",
                 font=("Consolas", 8)).pack(side="right")

        body = tk.Frame(row, bg="#1f2937")
        body.pack(fill="x", padx=10, pady=(0, 6))

        text_widget = tk.Text(body, height=2, wrap="word", bg="#111827", fg="#e5e7eb",
                              font=("Microsoft YaHei", 9), relief="flat", padx=8, pady=6)
        ref = item.get("refined") or item.get("raw", "")
        text_widget.insert("1.0", ref)
        text_widget.config(state="disabled")
        text_widget.pack(fill="x")

        btn_frame = tk.Frame(row, bg="#1f2937")
        btn_frame.pack(fill="x", padx=10, pady=(0, 6))
        def copy_text(t=ref):
            try:
                self.win.clipboard_clear()
                self.win.clipboard_append(t)
                self.win.update()
            except Exception:
                pass
        tk.Button(btn_frame, text="📋 复制", command=copy_text,
                  bg="#374151", fg="#f3f4f6", relief="flat",
                  font=("Microsoft YaHei", 8), padx=8).pack(side="right")

    def _do_refresh(self):
        items = self.refresh_fn()
        self._render_items(items)
