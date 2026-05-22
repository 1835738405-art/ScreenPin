"""主控制器模块

负责：
- 设置 Windows DPI 感知
- 创建现代化控制面板（暗色无边框）
- 管理全局热键、截图流程、固定窗口生命周期
- AI 分析器初始化与 API 设置管理
"""

import tkinter as tk
import ctypes

from . import config
from .ai import AIAnalyzer
from .hotkey import HotkeyManager
from .capture import CaptureOverlay
from .pinwindow import PinWindow

# ── DPI 感知 ──────────────────────────────────────────────

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except AttributeError:
    ctypes.windll.user32.SetProcessDPIAware()

# ── 配色 ──────────────────────────────────────────────────
PANEL_BG = '#2B2B2B'
PANEL_ACCENT = '#4FC3F7'
PANEL_SEPARATOR = '#3A3A3A'
PANEL_TEXT = '#FFFFFF'
PANEL_SUBTLE = '#888888'
PANEL_DIM = '#666666'


class ScreenPinApp:
    """ScreenPin 主控制器"""

    def __init__(self):
        self._root = tk.Tk()
        self._root.withdraw()
        self._root.title('ScreenPin')

        self._pin_windows: list[PinWindow] = []
        self._capture_active = False
        self._panel_drag = {'x': 0, 'y': 0}

        # AI 分析器
        self._cfg = config.load()
        self._analyzer = AIAnalyzer(self._cfg)

        self._hotkey = HotkeyManager(self._on_hotkey)
        self._show_control_panel()

    # ── 启动 ───────────────────────────────────────────────

    def run(self):
        self._hotkey.start()
        self._warmup_ocr()
        self._root.mainloop()

    def _warmup_ocr(self):
        """后台预加载 OCR 引擎，避免首次使用时等待"""
        import threading
        from PIL import Image
        def warmup():
            self._analyzer.ocr_extract_async(Image.new('RGB', (1, 1)), lambda _: None)
        threading.Thread(target=warmup, daemon=True).start()

    # ── 控制面板 ───────────────────────────────────────────

    def _show_control_panel(self):
        panel = tk.Toplevel(self._root)
        panel.overrideredirect(True)
        panel.attributes('-topmost', True)
        panel.config(bg=PANEL_BG)
        panel.resizable(False, False)

        # ── 标题栏 ──
        bar = tk.Frame(panel, bg=PANEL_BG, height=30)
        bar.pack(fill='x')
        bar.pack_propagate(False)

        tk.Label(
            bar, text='ScreenPin', font=('Microsoft YaHei UI', 9, 'bold'),
            bg=PANEL_BG, fg=PANEL_TEXT,
        ).pack(side='left', padx=14, pady=6)

        # 关闭按钮
        close_btn = tk.Label(
            bar, text='×', font=('Arial', 14),
            bg=PANEL_BG, fg=PANEL_SUBTLE, cursor='hand2',
        )
        close_btn.pack(side='right', padx=10, pady=2)
        close_btn.bind('<Button-1>', lambda e: panel.withdraw())
        close_btn.bind('<Enter>', lambda e: close_btn.config(fg='#E53935'))
        close_btn.bind('<Leave>', lambda e: close_btn.config(fg=PANEL_SUBTLE))

        # 标题栏可拖拽
        bar.bind('<ButtonPress-1>', self._on_panel_drag_start)
        bar.bind('<B1-Motion>', self._on_panel_drag_move)

        # ── 分隔线 ──
        tk.Frame(panel, bg=PANEL_SEPARATOR, height=1).pack(fill='x')

        # ── 内容区 ──
        content = tk.Frame(panel, bg=PANEL_BG)
        content.pack(fill='both', expand=True, padx=24)

        tk.Label(
            content, text='截屏固定工具',
            font=('Microsoft YaHei UI', 13, 'bold'),
            bg=PANEL_BG, fg=PANEL_TEXT,
        ).pack(pady=(18, 2))

        tk.Label(
            content, text='Ctrl + Shift + X  启动截图',
            font=('Microsoft YaHei UI', 9),
            bg=PANEL_BG, fg=PANEL_SUBTLE,
        ).pack(pady=(2, 18))

        # 截图按钮
        btn = tk.Button(
            content, text='立即截图',
            font=('Microsoft YaHei UI', 10, 'bold'),
            bg=PANEL_ACCENT, fg=PANEL_TEXT,
            activebackground='#29B6F6', activeforeground=PANEL_TEXT,
            relief='flat', bd=0, padx=32, pady=8,
            cursor='hand2',
            command=self.start_capture,
        )
        btn.pack()

        # API 设置入口（显眼、易点击）
        settings_btn = tk.Button(
            content, text='API 设置',
            font=('Microsoft YaHei UI', 9),
            bg='#3A3A3A', fg=PANEL_SUBTLE,
            activebackground='#4A4A4A', activeforeground=PANEL_TEXT,
            relief='flat', bd=0, padx=16, pady=4,
            cursor='hand2',
            command=self._show_settings,
        )
        settings_btn.pack(pady=(10, 0))

        # ── 底部 ──
        bottom = tk.Frame(content, bg=PANEL_BG)
        bottom.pack(fill='x', pady=(18, 14))

        status_label = tk.Label(
            bottom, text='已固定: 0 个',
            font=('Microsoft YaHei UI', 8),
            bg=PANEL_BG, fg=PANEL_DIM,
        )
        status_label.pack(side='left')
        self._status_label = status_label

        exit_link = tk.Label(
            bottom, text='退出', font=('Microsoft YaHei UI', 9),
            bg=PANEL_BG, fg=PANEL_DIM, cursor='hand2',
        )
        exit_link.pack(side='right')
        exit_link.bind('<Button-1>', lambda e: self.shutdown())
        exit_link.bind('<Enter>', lambda e: exit_link.config(fg='#E53935'))
        exit_link.bind('<Leave>', lambda e: exit_link.config(fg=PANEL_DIM))

        self._control_panel = panel
        self._root.after(100, self._update_status)

    # ── 设置对话框 ─────────────────────────────────────────

    def _show_settings(self):
        """API 配置对话框"""
        dlg = tk.Toplevel(self._root)
        dlg.title('API 设置')
        dlg.configure(bg='#2B2B2B')
        dlg.attributes('-topmost', True)
        dlg.resizable(False, False)

        # 标题栏
        bar = tk.Frame(dlg, bg='#2B2B2B', height=30)
        bar.pack(fill='x')
        bar.pack_propagate(False)
        tk.Label(bar, text='  API 设置', font=('Microsoft YaHei UI', 9, 'bold'),
                 bg='#2B2B2B', fg=PANEL_TEXT).pack(side='left', pady=6)
        tk.Frame(dlg, bg=PANEL_SEPARATOR, height=1).pack(fill='x')

        # 表单
        form = tk.Frame(dlg, bg='#2B2B2B')
        form.pack(fill='both', expand=True, padx=20, pady=16)

        fields = [
            ('API Base URL', 'api_base', 50),
            ('API Key', 'api_key', 50),
            ('Model', 'model', 30),
        ]

        entries = {}
        for i, (label, key, width) in enumerate(fields):
            tk.Label(form, text=label, font=('Microsoft YaHei UI', 9),
                     bg='#2B2B2B', fg=PANEL_SUBTLE).pack(anchor='w', pady=(8 if i > 0 else 0, 2))
            var = tk.StringVar(value=self._cfg.get(key, ''))
            entry = tk.Entry(form, textvariable=var, width=width,
                             font=('Consolas', 9),
                             bg='#1E1E1E', fg=PANEL_TEXT,
                             insertbackground='white',
                             relief='flat', bd=4)
            if key == 'api_key':
                entry.config(show='•')
            entry.pack(fill='x', ipady=4)
            entries[key] = var

        # 按钮
        btn_frame = tk.Frame(dlg, bg='#2B2B2B')
        btn_frame.pack(fill='x', padx=20, pady=(0, 16))

        def save_settings():
            for key, var in entries.items():
                self._cfg[key] = var.get()
            config.save(self._cfg)
            self._analyzer = AIAnalyzer(self._cfg)
            dlg.destroy()

        tk.Button(btn_frame, text='保存', font=('Microsoft YaHei UI', 10, 'bold'),
                  bg=PANEL_ACCENT, fg=PANEL_TEXT,
                  activebackground='#29B6F6', activeforeground=PANEL_TEXT,
                  relief='flat', bd=0, padx=20, pady=6,
                  cursor='hand2', command=save_settings).pack(side='right')

        tk.Button(btn_frame, text='取消', font=('Microsoft YaHei UI', 10),
                  bg='#3A3A3A', fg=PANEL_SUBTLE,
                  activebackground='#4A4A4A', activeforeground=PANEL_TEXT,
                  relief='flat', bd=0, padx=20, pady=6,
                  cursor='hand2', command=dlg.destroy).pack(side='right', padx=8)

    # ── 面板拖拽 ───────────────────────────────────────────

    def _on_panel_drag_start(self, event):
        self._panel_drag['x'] = event.x_root
        self._panel_drag['y'] = event.y_root

    def _on_panel_drag_move(self, event):
        p = self._control_panel
        dx = event.x_root - self._panel_drag['x']
        dy = event.y_root - self._panel_drag['y']
        p.geometry(f'+{p.winfo_x() + dx}+{p.winfo_y() + dy}')
        self._panel_drag['x'] = event.x_root
        self._panel_drag['y'] = event.y_root

    def _update_status(self):
        count = sum(1 for pw in self._pin_windows if pw.window.winfo_exists())
        self._status_label.config(text=f'已固定: {count} 个')
        self._root.after(2000, self._update_status)

    # ── 截图流程 ──────────────────────────────────────────

    def _on_hotkey(self):
        if not self._capture_active:
            self._root.after(0, self.start_capture)

    def start_capture(self):
        if self._capture_active:
            return
        self._capture_active = True

        self._control_panel.withdraw()
        self._root.update_idletasks()
        self._root.after(50, self._do_capture)

    def _do_capture(self):
        CaptureOverlay(self._root, self._on_capture_done).start()

    def _on_capture_done(self, image, x, y, w, h):
        self._capture_active = False
        self._control_panel.deiconify()

        if image is None:
            return

        pin = PinWindow(self._root, image, analyzer=self._analyzer)
        self._pin_windows.append(pin)

        self._pin_windows = [
            pw for pw in self._pin_windows
            if pw.window.winfo_exists()
        ]

    # ── 退出 ───────────────────────────────────────────────

    def shutdown(self):
        self._hotkey.stop()
        for pw in self._pin_windows:
            try:
                pw.destroy()
            except Exception:
                pass
        self._control_panel.destroy()
        self._root.destroy()
