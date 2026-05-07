#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
番茄钟桌面应用 - Pomodoro Timer
功能：计时、自定义设置、任务记录、系统托盘、界面美化
"""

import tkinter as tk
from tkinter import messagebox
import json
import os
from datetime import datetime

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False

try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

# ============================================================
# 常量定义
# ============================================================
WORK = "work"
SHORT_BREAK = "short_break"
LONG_BREAK = "long_break"

DEFAULT_SETTINGS = {
    "work_minutes": 25,
    "short_break_minutes": 5,
    "long_break_minutes": 15,
    "long_break_interval": 4,
    "auto_start_break": False,
    "auto_start_work": False,
}

COLORS = {
    "bg_dark": "#3B2F2F",
    "bg_medium": "#4A3C31",
    "bg_light": "#3B2F2F",
    "accent_work": "#D4A574",
    "accent_break": "#C49A6C",
    "accent_long_break": "#E8C9A0",
    "text_primary": "#F5E6D3",
    "text_secondary": "#D4B896",
    "text_dim": "#8A7460",
    "button_bg": "#5C4A3A",
    "button_hover": "#D4A574",
    "progress_bg": "#5C4A3A",
    "success": "#C49A6C",
    "warning": "#E8C9A0",
}

STATE_META = {
    WORK:        {"label": "工作时间", "color": COLORS["accent_work"],       "settings_key": "auto_start_break"},
    SHORT_BREAK: {"label": "短休息",   "color": COLORS["accent_break"],      "settings_key": "auto_start_work"},
    LONG_BREAK:  {"label": "长休息",   "color": COLORS["accent_long_break"], "settings_key": "auto_start_work"},
}

BTN_PRIMARY = {"font": ("Segoe UI", 10), "bg": COLORS["button_bg"],
               "fg": COLORS["text_primary"], "relief": "flat", "padx": 8, "pady": 2}

# ============================================================
# 数据管理
# ============================================================
DATA_DIR = os.path.join(os.path.expanduser("~"), ".pomodoro_timer")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

_history_cache = None


def ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _today_str():
    return datetime.now().strftime("%Y-%m-%d")


def load_json(filepath, default=None):
    if default is None:
        default = {}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(filepath, data):
    ensure_data_dir()
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_settings():
    settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
    for key, val in DEFAULT_SETTINGS.items():
        if key not in settings:
            settings[key] = val
    return settings


def save_settings(settings):
    save_json(SETTINGS_FILE, settings)


def load_history():
    global _history_cache
    if _history_cache is None:
        _history_cache = load_json(HISTORY_FILE, [])
    return _history_cache


def _invalidate_history_cache():
    global _history_cache
    _history_cache = None


def save_session(session_type, duration_minutes):
    history = load_history()
    history.append({
        "type": session_type,
        "duration": duration_minutes,
        "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "date": _today_str(),
    })
    save_json(HISTORY_FILE, history)
    _invalidate_history_cache()


def _get_today_work_sessions():
    today = _today_str()
    return [s for s in load_history()
            if s.get("date") == today and s.get("type") == WORK]


def _format_time(seconds):
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def get_today_count():
    return len(_get_today_work_sessions())


def get_today_total_minutes():
    return sum(s.get("duration", 0) for s in _get_today_work_sessions())


# ============================================================
# 番茄钟计时器核心
# ============================================================
class PomodoroTimer:
    def __init__(self, root):
        self.root = root
        self.settings = load_settings()
        self.state = WORK
        self.running = False
        self.paused = False
        self.remaining_seconds = self.settings["work_minutes"] * 60
        self.pomodoro_count = 0
        self.on_tick = None
        self.on_complete = None
        self._timer = None

    def get_duration(self, state=None):
        if state is None:
            state = self.state
        if state == WORK:
            return self.settings["work_minutes"] * 60
        elif state == SHORT_BREAK:
            return self.settings["short_break_minutes"] * 60
        else:
            return self.settings["long_break_minutes"] * 60

    def start(self):
        if self.running and not self.paused:
            return
        self.running = True
        self.paused = False
        self._tick()

    def pause(self):
        self.paused = True

    def resume(self):
        if self.paused:
            self.paused = False
            self._tick()

    def reset(self):
        self.running = False
        self.paused = False
        if self._timer:
            self.root.after_cancel(self._timer)
        self.remaining_seconds = self.get_duration()

    def skip(self):
        self._complete_session()

    def _tick(self):
        if not self.running or self.paused:
            return
        if self.remaining_seconds > 0:
            self.remaining_seconds -= 1
            if self.on_tick:
                self.on_tick(self.remaining_seconds, self.get_duration(), self.state)
            self._timer = self.root.after(1000, self._tick)
        else:
            self._complete_session()

    def _complete_session(self):
        completed_state = self.state
        duration = self.get_duration() // 60
        save_session(completed_state, duration)

        if completed_state == WORK:
            self.pomodoro_count += 1
            interval = self.settings["long_break_interval"]
            self.state = LONG_BREAK if self.pomodoro_count % interval == 0 else SHORT_BREAK
        else:
            self.state = WORK

        self.remaining_seconds = self.get_duration()

        if self.on_complete:
            self.on_complete(completed_state, self.state)

        auto_start = self.settings[STATE_META[completed_state]["settings_key"]]
        if auto_start:
            self.start()
        else:
            self.running = False

    def reload_settings(self):
        self.settings = load_settings()
        if not self.running:
            self.remaining_seconds = self.get_duration()


# ============================================================
# 圆形进度条
# ============================================================
class CircularProgress(tk.Canvas):
    def __init__(self, parent, size=300, bg_color=COLORS["bg_dark"], **kwargs):
        super().__init__(parent, width=size, height=size,
                         bg=bg_color, highlightthickness=0, **kwargs)
        self.size = size
        self.center = size // 2
        self.radius = size // 2 - 20
        self.progress = 1.0
        self.color = COLORS["accent_work"]

        cx, cy, r = self.center, self.center, self.radius
        self.create_oval(cx - r, cy - r, cx + r, cy + r,
                         width=8, outline=COLORS["progress_bg"])
        inner_r = r - 25
        self.create_oval(cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r,
                         fill=COLORS["bg_medium"], outline="")
        self._arc_id = None
        self._draw_arc()

    def set_progress(self, progress, color=None):
        self.progress = max(0, min(1, progress))
        if color:
            self.color = color
        self._draw_arc()

    def _draw_arc(self):
        if self._arc_id:
            self.delete(self._arc_id)
            self._arc_id = None
        if self.progress > 0:
            cx, cy, r = self.center, self.center, self.radius
            extent = self.progress * 359.999
            self._arc_id = self.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=90, extent=-extent, width=8,
                style="arc", outline=self.color)


# ============================================================
# 设置对话框
# ============================================================
class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, settings, on_save):
        super().__init__(parent)
        self.title("设置")
        self.geometry("380x420")
        self.resizable(False, False)
        self.configure(bg=COLORS["bg_dark"])
        self.settings = settings.copy()
        self.on_save = on_save
        self.transient(parent)
        self.grab_set()
        self._create_widgets()

    def _create_widgets(self):
        main = tk.Frame(self, bg=COLORS["bg_dark"], padx=20, pady=15)
        main.pack(fill="both", expand=True)

        tk.Label(main, text="番茄钟设置", font=("Segoe UI", 14, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["text_primary"]).pack(pady=(0, 15))

        fields = [
            ("工作时长 (分钟):", "work_minutes", 1, 60),
            ("短休息时长 (分钟):", "short_break_minutes", 1, 30),
            ("长休息时长 (分钟):", "long_break_minutes", 1, 60),
            ("长休息间隔 (番茄数):", "long_break_interval", 1, 10),
        ]

        self.vars = {}
        for label, key, min_val, max_val in fields:
            row = tk.Frame(main, bg=COLORS["bg_dark"])
            row.pack(fill="x", pady=5)
            tk.Label(row, text=label, font=("Segoe UI", 10),
                     bg=COLORS["bg_dark"], fg=COLORS["text_secondary"],
                     width=20, anchor="w").pack(side="left")
            var = tk.StringVar(value=str(self.settings[key]))
            self.vars[key] = var
            spin = tk.Spinbox(row, from_=min_val, to=max_val, textvariable=var,
                              width=8, font=("Segoe UI", 10), bg=COLORS["button_bg"],
                              fg=COLORS["text_primary"], buttonbackground=COLORS["button_bg"])
            spin.pack(side="right")

        self.auto_break_var = tk.BooleanVar(value=self.settings.get("auto_start_break", False))
        self.auto_work_var = tk.BooleanVar(value=self.settings.get("auto_start_work", False))

        tk.Checkbutton(main, text="工作结束后自动开始休息",
                       variable=self.auto_break_var, font=("Segoe UI", 10),
                       bg=COLORS["bg_dark"], fg=COLORS["text_secondary"],
                       selectcolor=COLORS["button_bg"], activebackground=COLORS["bg_dark"]).pack(pady=5, anchor="w")

        tk.Checkbutton(main, text="休息结束后自动开始工作",
                       variable=self.auto_work_var, font=("Segoe UI", 10),
                       bg=COLORS["bg_dark"], fg=COLORS["text_secondary"],
                       selectcolor=COLORS["button_bg"], activebackground=COLORS["bg_dark"]).pack(pady=5, anchor="w")

        btn_frame = tk.Frame(main, bg=COLORS["bg_dark"])
        btn_frame.pack(fill="x", pady=(15, 0))

        tk.Button(btn_frame, text="保存", command=self._save, font=("Segoe UI", 10),
                  bg=COLORS["accent_work"], fg="white", relief="flat",
                  padx=20, pady=5).pack(side="right", padx=5)
        tk.Button(btn_frame, text="取消", command=self.destroy, font=("Segoe UI", 10),
                  bg=COLORS["button_bg"], fg=COLORS["text_primary"], relief="flat",
                  padx=20, pady=5).pack(side="right")

    def _save(self):
        try:
            for key, var in self.vars.items():
                self.settings[key] = int(var.get())
            self.settings["auto_start_break"] = self.auto_break_var.get()
            self.settings["auto_start_work"] = self.auto_work_var.get()
            self.on_save(self.settings)
            self.destroy()
        except ValueError:
            messagebox.showerror("错误", "请输入有效的数字", parent=self)


# ============================================================
# 历史记录对话框
# ============================================================
class HistoryDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("历史记录")
        self.geometry("450x400")
        self.configure(bg=COLORS["bg_dark"])
        self.transient(parent)
        self._create_widgets()

    def _create_widgets(self):
        main = tk.Frame(self, bg=COLORS["bg_dark"], padx=15, pady=10)
        main.pack(fill="both", expand=True)

        tk.Label(main, text="番茄钟历史记录", font=("Segoe UI", 14, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["text_primary"]).pack(pady=(0, 10))

        stats_text = f"今日完成: {get_today_count()} 个番茄钟  |  总计: {get_today_total_minutes()} 分钟"
        tk.Label(main, text=stats_text, font=("Segoe UI", 11),
                 bg=COLORS["bg_dark"], fg=COLORS["accent_work"]).pack(pady=(0, 10))

        list_frame = tk.Frame(main, bg=COLORS["bg_medium"])
        list_frame.pack(fill="both", expand=True)

        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")

        self.listbox = tk.Listbox(list_frame, font=("Consolas", 10),
                                  bg=COLORS["bg_medium"], fg=COLORS["text_primary"],
                                  selectbackground=COLORS["bg_light"],
                                  yscrollcommand=scrollbar.set, relief="flat")
        self.listbox.pack(fill="both", expand=True)
        scrollbar.config(command=self.listbox.yview)

        history = load_history()
        for record in reversed(history[-100:]):
            type_name = STATE_META.get(record["type"], {}).get("label", "未知")
            text = f"{record['completed_at']}  [{type_name}]  {record['duration']}分钟"
            self.listbox.insert(tk.END, text)


# ============================================================
# 主应用窗口
# ============================================================
class PomodoroApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.geometry("400x580")
        self.root.resizable(False, False)
        self.root.configure(bg=COLORS["bg_dark"])

        try:
            self.root.iconbitmap(default="")
        except tk.TclError:
            pass

        self.timer = PomodoroTimer(self.root)
        self.timer.on_tick = self._on_tick
        self.timer.on_complete = self._on_complete

        self.tray_icon = None
        self.is_minimized = False

        self._create_widgets()
        self._refresh_ui()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        if HAS_TRAY:
            self._setup_tray()

    def _create_widgets(self):
        main_frame = tk.Frame(self.root, bg=COLORS["bg_dark"])
        main_frame.pack(fill="both", expand=True, padx=20, pady=15)

        header = tk.Frame(main_frame, bg=COLORS["bg_dark"])
        header.pack(fill="x", pady=(0, 10))

        tk.Label(header, text="番茄钟", font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg_dark"], fg=COLORS["text_primary"]).pack(side="left")

        tk.Button(header, text="设置", command=self._open_settings, **BTN_PRIMARY).pack(side="right", padx=2)
        tk.Button(header, text="历史", command=self._open_history, **BTN_PRIMARY).pack(side="right", padx=2)

        self.status_label = tk.Label(main_frame, text="工作时间", font=("Segoe UI", 12),
                                     bg=COLORS["bg_dark"], fg=COLORS["text_secondary"])
        self.status_label.pack(pady=(5, 5))

        self.progress = CircularProgress(main_frame, size=280)
        self.progress.pack(pady=10)

        self.time_label = tk.Label(self.progress, text="25:00",
                                   font=("Segoe UI", 42, "bold"),
                                   bg=COLORS["bg_medium"], fg=COLORS["text_primary"])
        self.time_label.place(relx=0.5, rely=0.45, anchor="center")

        self.count_label = tk.Label(self.progress, text="🍅 0",
                                    font=("Segoe UI", 12),
                                    bg=COLORS["bg_medium"], fg=COLORS["text_secondary"])
        self.count_label.place(relx=0.5, rely=0.7, anchor="center")

        controls = tk.Frame(main_frame, bg=COLORS["bg_dark"])
        controls.pack(fill="x", pady=15)

        self.start_btn = tk.Button(controls, text="开始", font=("Segoe UI", 12, "bold"),
                                   bg=COLORS["accent_work"], fg="white", relief="flat",
                                   padx=30, pady=8, command=self._toggle_timer)
        self.start_btn.pack(side="left", expand=True, padx=5)

        tk.Button(controls, text="重置", font=("Segoe UI", 11),
                  bg=COLORS["button_bg"], fg=COLORS["text_primary"], relief="flat",
                  padx=20, pady=8, command=self._reset_timer).pack(side="left", padx=5)

        tk.Button(controls, text="跳过", font=("Segoe UI", 11),
                  bg=COLORS["button_bg"], fg=COLORS["text_primary"], relief="flat",
                  padx=20, pady=8, command=self._skip_session).pack(side="left", padx=5)

        self.info_label = tk.Label(main_frame, text="专注工作，高效休息",
                                   font=("Segoe UI", 9),
                                   bg=COLORS["bg_dark"], fg=COLORS["text_dim"])
        self.info_label.pack(side="bottom", pady=5)

        self.dots_frame = tk.Frame(main_frame, bg=COLORS["bg_dark"])
        self.dots_frame.pack(pady=5)
        self._dot_labels = []
        self._build_dots()

    def _build_dots(self):
        for label in self._dot_labels:
            label.destroy()
        self._dot_labels.clear()
        self._last_dot_count = -1
        interval = self.timer.settings["long_break_interval"]
        for _ in range(interval):
            dot = tk.Label(self.dots_frame, text="●", font=("Segoe UI", 14),
                           bg=COLORS["bg_dark"], fg=COLORS["progress_bg"])
            dot.pack(side="left", padx=3)
            self._dot_labels.append(dot)

    def _update_dots(self):
        interval = self.timer.settings["long_break_interval"]
        if len(self._dot_labels) != interval:
            self._build_dots()
        completed = self.timer.pomodoro_count % interval
        if completed == self._last_dot_count:
            return
        self._last_dot_count = completed
        for i, label in enumerate(self._dot_labels):
            color = COLORS["accent_work"] if i < completed else COLORS["progress_bg"]
            label.config(fg=color)

    def _render(self, remaining, total, state):
        self.time_label.config(text=_format_time(remaining))
        progress = remaining / total if total > 0 else 0
        color = STATE_META[state]["color"]
        self.progress.set_progress(progress, color)

    def _refresh_ui(self):
        self._update_dots()
        state = self.timer.state
        remaining = self.timer.remaining_seconds
        total = self.timer.get_duration()
        self._render(remaining, total, state)
        self.status_label.config(text=STATE_META[state]["label"], fg=STATE_META[state]["color"])
        self.count_label.config(text=f"🍅 {self.timer.pomodoro_count}")
        if self.timer.running and not self.timer.paused:
            self.start_btn.config(text="暂停", bg=COLORS["warning"])
        else:
            self.start_btn.config(text="开始", bg=COLORS["accent_work"])

    def _on_tick(self, remaining, total, state):
        self._render(remaining, total, state)
        if not self.is_minimized:
            self.root.title(f"番茄钟 - {_format_time(remaining)}")

    def _on_complete(self, completed_state, next_state):
        self._play_sound()
        self._refresh_ui()
        if completed_state == WORK:
            msg = "完成一个番茄钟！休息一下吧"
        else:
            msg = "休息结束，继续工作！"
        self.info_label.config(text=msg)
        if self.tray_icon and self.is_minimized:
            try:
                self.tray_icon.notify(msg, "番茄钟")
            except AttributeError:
                pass

    def _toggle_timer(self):
        if not self.timer.running:
            self.timer.start()
        elif self.timer.paused:
            self.timer.resume()
        else:
            self.timer.pause()
        self._refresh_ui()

    def _reset_timer(self):
        self.timer.reset()
        self._refresh_ui()
        self.info_label.config(text="专注工作，高效休息")

    def _skip_session(self):
        self.timer.skip()

    def _play_sound(self):
        if HAS_WINSOUND:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

    def _open_settings(self):
        def on_save(new_settings):
            save_settings(new_settings)
            self.timer.reload_settings()
            self._refresh_ui()
        SettingsDialog(self.root, self.timer.settings, on_save)

    def _open_history(self):
        HistoryDialog(self.root)

    def _setup_tray(self):
        image = Image.new("RGB", (64, 64), COLORS["accent_work"])
        draw = ImageDraw.Draw(image)
        draw.ellipse([8, 8, 56, 56], fill="white")

        menu = pystray.Menu(
            pystray.MenuItem("显示窗口", self._show_window),
            pystray.MenuItem("开始/暂停", self._toggle_timer),
            pystray.MenuItem("重置", self._reset_timer),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self._quit_app),
        )
        self.tray_icon = pystray.Icon("pomodoro", image, "番茄钟", menu)

        import threading
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _show_window(self, icon=None, item=None):
        self.is_minimized = False
        self.root.after(0, self._restore_window)

    def _restore_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _on_close(self):
        if HAS_TRAY:
            self.is_minimized = True
            self.root.withdraw()
        else:
            self._quit_app()

    def _quit_app(self):
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ensure_data_dir()
    app = PomodoroApp()
    app.run()
