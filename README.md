# 语音小助手 v3.0

> 极简全局语音输入工具。**Win+Z** 一按即录，说完自动转写 + 加标点 + 输出到光标位置。

## ✨ 特性

- 🎙️ **全局快捷键录音** — Win+Z（可自定义）
- 🤖 **本地 ASR** — FireRedASR2-AED (1.1B, CUDA 加速, CER 3.05%)
- 📝 **自动加标点** — FireRedPunc (本地, 406MB, F1 78.9%)
- 🎨 **多主题悬浮窗** — 4 套主题 + 右键切换
- 📋 **转写历史** — 50 条滚动 + 复制/清空
- 📐 **边缘吸附** — 拖到屏幕边自动贴齐
- 🔕 **不抢焦点** — WS_EX_TOOLWINDOW + WS_EX_NOACTIVATE
- 💻 **完全本地** — 数据不上传，隐私可控

## 📸 截图

![idle](https://placeholder) — 蓝紫渐变 + 状态灯 + 快捷键徽标

## 🚀 系统要求

- **OS**: Windows 10/11
- **Python**: 3.11
- **GPU**: NVIDIA（CUDA 加速 ASR/Punc）
- **D 盘模型**:
  - `D:\voice_bat_models\FireRedASR2-AED` (~1.2GB)
  - `D:\voice_bat_models\FireRedPunc` (~400MB)

## 📦 安装

```bash
# 1. 复制 venv（用源项目 .venv311）
cp -r "G:/workspace/Project_20_voice_assistant/.venv311" "F:/workspace/Project_31_voice_assistant/.venv311"

# 2. 安装 Punc 依赖
.venv311/Scripts/pip install transformers==4.57.6 sentencepiece==0.2.0

# 3. Patch transformers（fireRedPunc 兼容 torch 2.5）
# 编辑 .venv311/Lib/site-packages/transformers/utils/import_utils.py
# 把 check_torch_load_is_safe 函数体改成 return
# (因为 transformers 4.57 要求 torch 2.6+，但 FireRedPunc 跟 torch 2.5 实际能跑)

# 4. 跑起来
.venv311/Scripts/python main.py
```

## 🎯 使用

- **Win+Z**: 开始/停止录音
- **右键浮窗**: 切换主题 / 整理开关 / 查看历史 / 退出
- **拖动浮窗**: 自由移动；松手自动边缘吸附
- **双击浮窗**: 录音
- **关闭按钮**: 退出

## 🎨 4 套主题

- 🟣 **渐变活力**（默认）— 蓝紫渐变
- 🌑 **深色磨砂** — 深灰渐变
- ☀️ **浅色亮底** — 纯白
- ⚫ **极简黑白** — 纯黑

## 🛠️ 技术栈

- **GUI**: tkinter (Canvas 自绘) + Win32 SetWindowRgn 切圆角
- **ASR**: FireRedASR2-AED (AED 架构, 12 层 Conformer + Transformer 解码)
- **Punc**: FireRedPunc (BERT, 21128 vocab, 5 类: 空格/，/。/？/！)
- **音频**: sounddevice + numpy (实时 RMS 音量)
- **输入**: pydirectinput (键盘模拟) + win32gui (前台窗口)
- **快捷键**: ctypes.windll.user32.GetAsyncKeyState (轮询)

## 📁 项目结构

```
F:\workspace\Project_31_voice_assistant\
├── main.py                       # 入口
├── config.json                   # 配置
├── requirements.txt
├── README.md
├── assets/notification.wav       # 提示音
├── src/
│   ├── core/
│   │   ├── audio_recorder.py     # 录音 + 实时音量
│   │   ├── qwen3_asr_transcriber.py
│   │   ├── firered_asr_transcriber.py    # FireRedASR2-AED
│   │   ├── firered_punc.py              # FireRedPunc 加标点
│   │   ├── ollama_refiner.py            # (可选, 默认关闭)
│   │   ├── keyboard_typer.py
│   │   ├── history_manager.py            # 转写历史
│   │   └── worker_thread.py
│   ├── ui/
│   │   └── float_window.py        # 240×72 悬浮窗
│   └── utils/
│       ├── config_manager.py
│       ├── log_manager.py
│       ├── auto_start.py
│       └── desktop_shortcut.py
└── 开发需求文档.txt / 设计文档.md
```

## ⚙️ 配置

`config.json` 关键字段：

```json
{
  "asr": {
    "engine": "firered_asr",  // 或 "qwen3_asr"
    "model_path": "D:\\voice_bat_models\\FireRedASR2-AED"
  },
  "ui": {
    "theme": "gradient",  // gradient / dark / light / minimal
    "alpha": 0.95,
    "auto_snap": true
  },
  "keyboard": {
    "hotkey": "win+z"  // 或 "ctrl+alt+r"
  },
  "ollama": {
    "refiner_enabled": false  // 默认关闭（避免 CPU 卡顿）
  }
}
```

## 🐛 已知问题

- **sentencepiece 0.2.0+** 在 Windows Python 3.11 上：必须固定 0.2.0
- **transformers 4.57+** 要求 torch 2.6+：已通过 patch 绕过
- **torch 2.10+** 破坏 c10.dll：保持 torch 2.5.1+cu121

## 📝 License

MIT
