"""浮动固定窗口模块

在桌面上创建无边框、始终置顶的截图展示窗口。
支持：等比例边缘缩放、拖拽移动、右键菜单（OCR 提取 / AI 分析）、透明度调节、复制到剪贴板、保存。
"""

import tkinter as tk
import ctypes
from io import BytesIO
from PIL import Image, ImageTk

# ── 配色 ──────────────────────────────────────────────────
ACCENT = '#4FC3F7'
BORDER_COLOR = '#333333'
CLOSE_RED = '#E53935'
RESULT_BG = '#1E1E1E'
RESULT_FG = '#CCCCCC'

RESIZE_MARGIN = 5
MIN_SIZE = 60

CURSOR_MAP = {
    'nw': 'size_nw_se', 'se': 'size_nw_se',
    'ne': 'size_ne_sw', 'sw': 'size_ne_sw',
    'n': 'size_ns',     's': 'size_ns',
    'w': 'size_we',     'e': 'size_we',
}


class PinWindow:
    """固定在桌面最前端的截图窗口 —— 等比例缩放"""

    def __init__(self, root: tk.Tk, image: Image.Image, analyzer=None):
        self._root = root
        self._original = image
        self._ar = image.width / image.height
        self._opacity = 1.0
        self._analyzer = analyzer  # AIAnalyzer 实例

        self._drag_mode: str | None = None
        self._drag_start = (0, 0)
        self._geom_start = (0, 0, 0, 0)
        self._drawn_size = (0, 0)

        self._build_window()
        self._build_menu()

    # ── 窗口构建 ───────────────────────────────────────────

    def _build_window(self):
        B = 1  # 边框宽

        self._window = tk.Toplevel(self._root)
        self._window.overrideredirect(True)
        self._window.attributes('-topmost', True)
        self._window.config(bg=BORDER_COLOR)

        self._canvas = tk.Canvas(
            self._window, bg='#000000', highlightthickness=0, bd=0,
        )
        self._canvas.pack(fill='both', expand=True, padx=B, pady=B)

        iw, ih = self._original.size
        self._win_w = iw + B * 2
        self._win_h = ih + B * 2
        self._window.geometry(f'{self._win_w}x{self._win_h}')

        self._window.update_idletasks()
        cw = self._canvas.winfo_width() or iw
        ch = self._canvas.winfo_height() or ih
        self._redraw(cw, ch)

        # 事件
        self._canvas.bind('<Motion>',           self._on_motion)
        self._canvas.bind('<ButtonPress-1>',    self._on_press)
        self._canvas.bind('<B1-Motion>',        self._on_drag)
        self._canvas.bind('<ButtonRelease-1>',  self._on_release)
        self._canvas.bind('<Configure>',        self._on_configure)
        self._canvas.bind('<Button-3>',         self._show_menu)

    def _redraw(self, cw: int, ch: int):
        """在画布上绘制缩放后的图片 + 关闭按钮 + 手柄"""
        self._canvas.delete('all')
        self._drawn_size = (cw, ch)

        display = self._original.resize((cw, ch), Image.LANCZOS)
        self._tk_img = ImageTk.PhotoImage(display)
        self._canvas.create_image(cw // 2, ch // 2, image=self._tk_img)

        self._draw_close_btn(cw)
        self._draw_grip(cw, ch)

    # ── 关闭按钮（极简：无底色 ×，悬浮才出现红底）─────────

    def _draw_close_btn(self, cw: int):
        r = 5
        cx, cy = cw - r - 6, r + 6
        x1, y1 = cx - r, cy - r
        x2, y2 = cx + r, cy + r

        self._close_bg = self._canvas.create_oval(
            x1, y1, x2, y2, fill='', outline='', tags='close')
        self._close_x = self._canvas.create_text(
            cx, cy, text='×', font=('Arial', 7, 'bold'),
            fill='#444444', tags='close')

        self._canvas.tag_bind('close', '<Button-1>', lambda e: self.destroy())
        self._canvas.tag_bind('close', '<Enter>', lambda e: (
            self._canvas.itemconfig(self._close_bg, fill=CLOSE_RED),
            self._canvas.itemconfig(self._close_x, fill='#FFFFFF'),
        ))
        self._canvas.tag_bind('close', '<Leave>', lambda e: (
            self._canvas.itemconfig(self._close_bg, fill=''),
            self._canvas.itemconfig(self._close_x, fill='#444444'),
        ))

    # ── 缩放手柄 ───────────────────────────────────────────

    def _draw_grip(self, cw: int, ch: int):
        s = 10
        x0, y0 = cw - s, ch - s
        for i in range(3):
            x = x0 + i * 4
            y = y0 + (3 - i) * 4
            self._canvas.create_line(
                x, y0 + s, x0 + s, y, fill='#555555', width=1.2, tags='grip')

    # ── 边缘检测 ──────────────────────────────────────────

    def _get_edge(self, x: int, y: int) -> str | None:
        m = RESIZE_MARGIN
        l = x < m
        r = x > self._win_w - m
        t = y < m
        b = y > self._win_h - m

        if l and t: return 'nw'
        if r and t: return 'ne'
        if l and b: return 'sw'
        if r and b: return 'se'
        if l: return 'w'
        if r: return 'e'
        if t: return 'n'
        if b: return 's'
        return None

    # ── 鼠标事件 ──────────────────────────────────────────

    def _on_motion(self, event):
        edge = self._get_edge(event.x, event.y)
        self._canvas.config(cursor=CURSOR_MAP.get(edge, 'arrow'))

    def _on_press(self, event):
        self._drag_mode = self._get_edge(event.x, event.y) or 'move'
        self._drag_start = (event.x_root, event.y_root)
        self._geom_start = (
            self._window.winfo_x(), self._window.winfo_y(),
            self._win_w, self._win_h,
        )

    def _on_drag(self, event):
        if self._drag_mode is None:
            return

        dx = event.x_root - self._drag_start[0]
        dy = event.y_root - self._drag_start[1]

        if self._drag_mode == 'move':
            x = self._geom_start[0] + dx
            y = self._geom_start[1] + dy
            self._window.geometry(f'+{x}+{y}')
            return

        self._apply_resize(dx, dy)

    def _apply_resize(self, dx: int, dy: int):
        """等比例缩放：根据拖拽方向和位移计算新尺寸，锁定宽高比"""
        ox, oy, ow, oh = self._geom_start
        mode = self._drag_mode
        ar = self._ar
        B = 1  # 边框
        # 画布尺寸 = 窗口尺寸 - 边框
        ocw, och = ow - B * 2, oh - B * 2

        # ── 1. 从拖拽位移算原始新画布尺寸 ──
        ncw, nch = ocw, och
        if 'e' in mode:
            ncw = max(MIN_SIZE, ocw + dx)
        if 'w' in mode:
            ncw = max(MIN_SIZE, ocw - dx)
        if 's' in mode:
            nch = max(MIN_SIZE, och + dy)
        if 'n' in mode:
            nch = max(MIN_SIZE, och - dy)

        # ── 2. 宽高比约束 ──
        if mode in ('e', 'w'):
            nch = ncw / ar
        elif mode in ('n', 's'):
            ncw = nch * ar
        else:  # 角落拖拽
            # 看哪个方向变化比例更大，选它做主方向
            wr = ncw / ocw if ocw > 0 else 1
            hr = nch / och if och > 0 else 1
            if abs(wr - 1) >= abs(hr - 1):
                nch = ncw / ar
            else:
                ncw = nch * ar

        # 二次约束（防止 AR 调整后尺寸太小）
        ncw = max(MIN_SIZE, int(ncw))
        nch = max(MIN_SIZE, int(nch))

        # ── 3. 窗口尺寸 = 画布尺寸 + 边框 ──
        nw = ncw + B * 2
        nh = nch + B * 2

        # ── 4. 位置计算 ──
        nx, ny = ox, oy
        if 'w' in mode:
            nx = ox + ow - nw
        if 'n' in mode:
            ny = oy + oh - nh

        # 边缘拖拽时，另一方向居中
        if mode in ('e', 'w'):
            ny = oy + (oh - nh) // 2
        if mode in ('n', 's'):
            nx = ox + (ow - nw) // 2

        self._window.geometry(f'{nw}x{nh}+{nx}+{ny}')
        self._win_w, self._win_h = nw, nh

    def _on_release(self, event):
        self._drag_mode = None

    def _on_configure(self, event):
        w, h = event.width, event.height
        if w < 20 or h < 20:
            return
        if (w, h) == self._drawn_size:
            return
        self._redraw(w, h)

    # ── 右键菜单 ───────────────────────────────────────────

    def _build_menu(self):
        self._menu = tk.Menu(self._window, tearoff=0)

        # 基础操作
        self._menu.add_command(label='复制到剪贴板', command=self._copy_to_clipboard)
        self._menu.add_command(label='保存为文件...', command=self._save_as)
        self._menu.add_separator()

        # AI 功能
        self._menu.add_command(label='提取文字 (OCR)', command=self._do_ocr)
        self._menu.add_command(label='AI 分析', command=self._do_ai_analyze)
        self._menu.add_separator()

        # 透明度
        sub = tk.Menu(self._menu, tearoff=0)
        for pct in (100, 80, 60, 40):
            sub.add_command(
                label=f'{pct}%',
                command=lambda v=pct: self.set_opacity(v / 100))
        self._menu.add_cascade(label='透明度', menu=sub)

        self._menu.add_separator()
        self._menu.add_command(label='关闭', command=self.destroy)

    def _show_menu(self, event):
        self._menu.post(event.x_root, event.y_root)

    # ── 透明度 ─────────────────────────────────────────────

    def set_opacity(self, value: float):
        self._opacity = max(0.1, min(1.0, value))
        self._window.attributes('-alpha', self._opacity)

    # ── 剪贴板 ─────────────────────────────────────────────

    def _copy_to_clipboard(self):
        buf = BytesIO()
        self._original.convert('RGB').save(buf, 'BMP')
        dib = buf.getvalue()[14:]

        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32

        u32.OpenClipboard(0)
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(dib))       # GMEM_MOVEABLE
        if h:
            p = k32.GlobalLock(h)
            if p:
                ctypes.memmove(p, dib, len(dib))
                k32.GlobalUnlock(h)
            u32.SetClipboardData(8, h)               # CF_DIB
        u32.CloseClipboard()

    # ── 保存 ───────────────────────────────────────────────

    def _save_as(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            parent=self._window, defaultextension='.png',
            filetypes=[('PNG 图片', '*.png'), ('JPEG', '*.jpg'), ('所有文件', '*.*')],
        )
        if path:
            self._original.save(path)

    # ── OCR & AI 分析（异步，不卡 UI）─────────────────────

    def _do_ocr(self):
        """OCR 提取文字（后台线程，不卡界面）"""
        if self._analyzer is None:
            self._show_result('错误', 'AI 分析器未初始化')
            return
        self._show_result('OCR 提取中...', '正在识别图片中的文字，请稍候...')

        def on_done(text):
            self._window.after(0, lambda: self._show_result('OCR 结果', text))

        self._analyzer.ocr_extract_async(self._original, on_done)

    def _do_ai_analyze(self):
        """AI 分析：OCR → LLM 流式输出"""
        if self._analyzer is None:
            self._show_result('错误', 'AI 分析器未初始化')
            return

        cfg = self._analyzer._config
        if not cfg.get('api_key'):
            self._show_result('配置提示',
                '请先在控制面板点击 API 设置 按钮配置 API Key。\n\n'
                '支持任意 OpenAI 兼容接口，例如:\n'
                '  API Base: https://api.deepseek.com/v1\n'
                '  Model: deepseek-chat')
            return

        # 立即创建结果窗口（流式追加内容）
        dlg, text_widget = self._create_result_window('AI 分析中...')

        def append(chunk):
            def _append():
                text_widget.config(state='normal')
                text_widget.insert('end', chunk)
                text_widget.see('end')
                text_widget.config(state='disabled')
            self._window.after(0, _append)

        def on_token(chunk):
            append(chunk)

        def on_done():
            pass  # 流结束，窗口保持打开

        def on_error(msg):
            append(f'\n\n[错误] {msg}')

        def on_ocr_done(ocr_text):
            if ocr_text.startswith('[未检测到') or ocr_text.startswith('[OCR') or ocr_text.startswith('[错误'):
                append(f'无法分析：{ocr_text}')
                return
            self._analyzer.analyze_stream(ocr_text, on_token, on_done, on_error)

        self._analyzer.ocr_extract_async(self._original, on_ocr_done)

    # ── 结果展示窗口 ──────────────────────────────────────

    def _show_result(self, title: str, content: str):
        """弹出结果窗口（一次性内容）"""
        dlg, tw = self._create_result_window(title)
        tw.insert('1.0', content)
        tw.config(state='disabled')

    def _create_result_window(self, title: str):
        """创建结果窗口，返回 (dialog, text_widget) 供流式追加"""
        dlg = tk.Toplevel(self._window)
        dlg.title(title)
        dlg.configure(bg=RESULT_BG)
        dlg.attributes('-topmost', True)
        dlg.minsize(400, 200)

        bar = tk.Frame(dlg, bg='#2B2B2B', height=32)
        bar.pack(fill='x')
        bar.pack_propagate(False)
        tk.Label(bar, text=f'  {title}', font=('Microsoft YaHei UI', 9, 'bold'),
                 bg='#2B2B2B', fg='#FFFFFF').pack(side='left', pady=6)

        close = tk.Label(bar, text='× ', font=('Arial', 14),
                         bg='#2B2B2B', fg='#888888', cursor='hand2')
        close.pack(side='right', padx=10, pady=2)
        close.bind('<Button-1>', lambda e: dlg.destroy())
        close.bind('<Enter>', lambda e: close.config(fg='#E53935'))
        close.bind('<Leave>', lambda e: close.config(fg='#888888'))

        tk.Frame(dlg, bg='#3A3A3A', height=1).pack(fill='x')

        frame = tk.Frame(dlg, bg=RESULT_BG, name='frame')
        frame.pack(fill='both', expand=True)

        text_widget = tk.Text(frame, wrap='word', bg=RESULT_BG, fg=RESULT_FG,
                              insertbackground='white', relief='flat', bd=0,
                              font=('Microsoft YaHei UI', 10), padx=12, pady=8,
                              name='text')
        scrollbar = tk.Scrollbar(frame, command=text_widget.yview)
        text_widget.configure(yscrollcommand=scrollbar.set)

        text_widget.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        return dlg, text_widget

    # ── 生命周期 ──────────────────────────────────────────

    def destroy(self):
        self._window.destroy()

    @property
    def window(self):
        return self._window
