"""截图区域选择覆盖层模块

创建全屏半透明覆盖层，用户拖拽鼠标选择截图区域。
支持多显示器、高 DPI 屏幕。
"""

import tkinter as tk
import ctypes
from PIL import Image, ImageGrab, ImageTk

# 选择框样式
SELECTION_COLOR = '#00BFFF'
SELECTION_WIDTH = 2
OVERLAY_STIPPLE = 'gray50'  # tkinter 内置的 50% 网点图案，模拟暗化效果


class CaptureOverlay:
    """全屏截图选择覆盖层

    流程：
    1. 截取全屏作为背景
    2. 覆盖半透明暗层
    3. 用户拖拽选择区域 → 暗层避开选区，露出清晰原图
    4. 松开鼠标 → 裁剪选区图像，回调通知调用方
    """

    def __init__(self, root: tk.Tk, on_complete):
        """
        Args:
            root: tkinter 根窗口
            on_complete: 选择完成回调，签名 (image, x, y, w, h)
                         image 为 PIL.Image 或 None（取消时）
        """
        self._root = root
        self._on_complete = on_complete

        self._start_x: int | None = None
        self._start_y: int | None = None
        self._overlay: tk.Toplevel | None = None
        self._canvas: tk.Canvas | None = None
        self._screenshot: Image.Image | None = None
        self._tk_image: ImageTk.PhotoImage | None = None
        self._selection_rect: int | None = None
        self._dark_rects: list[int] = []
        self._size_label: int | None = None

        # 全屏截图
        self._capture_full_screen()

    # ── 初始化 ─────────────────────────────────────────────

    def _capture_full_screen(self):
        """获取虚拟屏幕尺寸（覆盖所有显示器）并截取全屏"""
        user32 = ctypes.windll.user32
        self._screen_left = user32.GetSystemMetrics(76)    # SM_XVIRTUALSCREEN
        self._screen_top = user32.GetSystemMetrics(77)      # SM_YVIRTUALSCREEN
        self._screen_w = user32.GetSystemMetrics(78)        # SM_CXVIRTUALSCREEN
        self._screen_h = user32.GetSystemMetrics(79)        # SM_CYVIRTUALSCREEN

        self._screenshot = ImageGrab.grab(bbox=(
            self._screen_left,
            self._screen_top,
            self._screen_left + self._screen_w,
            self._screen_top + self._screen_h,
        ))

    # ── 启动 ───────────────────────────────────────────────

    def start(self):
        """显示覆盖层，开始等待用户选择"""
        self._build_overlay()
        self._bind_events()

    def _build_overlay(self):
        """构建全屏无边框覆盖窗口"""
        self._overlay = tk.Toplevel(self._root)
        self._overlay.overrideredirect(True)
        self._overlay.attributes('-topmost', True)
        self._overlay.config(cursor='crosshair')
        self._overlay.geometry(
            f"{self._screen_w}x{self._screen_h}+{self._screen_left}+{self._screen_top}"
        )
        self._overlay.lift()
        self._overlay.focus_force()

        self._canvas = tk.Canvas(
            self._overlay, highlightthickness=0,
            bg='black', cursor='crosshair',
        )
        self._canvas.pack(fill='both', expand=True)

        # 绘制全屏截图作为背景
        self._tk_image = ImageTk.PhotoImage(self._screenshot)
        self._canvas.create_image(0, 0, anchor='nw', image=self._tk_image)

        # 覆盖整屏暗化层（初始状态：全覆盖）
        self._dark_rects.append(
            self._canvas.create_rectangle(
                0, 0, self._screen_w, self._screen_h,
                fill='', outline='', stipple=OVERLAY_STIPPLE,
            )
        )

    def _bind_events(self):
        """绑定鼠标事件"""
        self._canvas.bind('<ButtonPress-1>', self._on_press)
        self._canvas.bind('<B1-Motion>', self._on_drag)
        self._canvas.bind('<ButtonRelease-1>', self._on_release)
        self._overlay.bind('<Escape>', self._on_cancel)

    # ── 鼠标事件处理 ──────────────────────────────────────

    def _on_press(self, event):
        self._start_x = event.x
        self._start_y = event.y
        # 创建选择框（初始为点）
        self._selection_rect = self._canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline=SELECTION_COLOR, width=SELECTION_WIDTH,
            dash=(6, 3),
        )
        # 创建尺寸标签
        self._size_label = self._canvas.create_text(
            event.x + 10, event.y - 10,
            text='', anchor='sw',
            fill=SELECTION_COLOR, font=('Consolas', 10, 'bold'),
        )

    def _on_drag(self, event):
        if self._start_x is None:
            return

        x1 = min(self._start_x, event.x)
        y1 = min(self._start_y, event.y)
        x2 = max(self._start_x, event.x)
        y2 = max(self._start_y, event.y)

        # 更新选择框
        self._canvas.coords(self._selection_rect, x1, y1, x2, y2)

        # 更新尺寸标签
        w, h = x2 - x1, y2 - y1
        self._canvas.coords(self._size_label, x2 + 10, y1 - 5)
        self._canvas.itemconfig(self._size_label, text=f'{w} × {h}')

        # 重建暗化层：4 个矩形围住选区
        self._redraw_dark_overlay(x1, y1, x2, y2)

    def _redraw_dark_overlay(self, x1, y1, x2, y2):
        """在选区外绘制 4 块暗化矩形，选区内部保持清晰"""
        for rid in self._dark_rects:
            self._canvas.delete(rid)
        self._dark_rects.clear()

        kw = {'fill': '', 'outline': '', 'stipple': OVERLAY_STIPPLE}
        # 上
        self._dark_rects.append(
            self._canvas.create_rectangle(0, 0, self._screen_w, y1, **kw))
        # 下
        self._dark_rects.append(
            self._canvas.create_rectangle(
                0, y2, self._screen_w, self._screen_h, **kw))
        # 左
        self._dark_rects.append(
            self._canvas.create_rectangle(0, y1, x1, y2, **kw))
        # 右
        self._dark_rects.append(
            self._canvas.create_rectangle(x2, y1, self._screen_w, y2, **kw))

    def _on_release(self, event):
        if self._start_x is None:
            return

        x1 = min(self._start_x, event.x)
        y1 = min(self._start_y, event.y)
        x2 = max(self._start_x, event.x)
        y2 = max(self._start_y, event.y)

        # 先关闭覆盖层，避免被截图捕捉
        self._overlay.destroy()
        self._overlay = None

        w, h = x2 - x1, y2 - y1
        if w < 10 or h < 10:
            self._on_complete(None, 0, 0, 0, 0)
            return

        cropped = self._screenshot.crop((x1, y1, x2, y2))
        abs_x = self._screen_left + x1
        abs_y = self._screen_top + y1
        self._on_complete(cropped, abs_x, abs_y, w, h)

    def _on_cancel(self, event):
        """按 Escape 取消截图"""
        if self._overlay is not None:
            self._overlay.destroy()
            self._overlay = None
        self._on_complete(None, 0, 0, 0, 0)
