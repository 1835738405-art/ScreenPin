"""全局热键管理模块

使用 pynput 监听全局键盘事件，注册 Ctrl+Shift+X 作为截图触发热键。
热键回调在后台线程中执行，通过 root.after() 调度到 tkinter 主线程。
"""

from pynput import keyboard


class HotkeyManager:
    """管理全局热键的注册与销毁"""

    def __init__(self, callback):
        """
        Args:
            callback: 热键触发时调用的函数（在后台线程中调用）
        """
        self._callback = callback
        self._listener: keyboard.GlobalHotKeys | None = None

    def start(self):
        """启动热键监听（非阻塞，在后台线程运行）"""
        self._listener = keyboard.GlobalHotKeys({
            '<ctrl>+<shift>+x': self._callback,
        })
        self._listener.start()

    def stop(self):
        """停止热键监听"""
        if self._listener is not None:
            self._listener.stop()
