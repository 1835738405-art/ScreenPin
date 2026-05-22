"""ScreenPin - 桌面截屏固定工具

将屏幕任意区域截图并固定在桌面最前端，解决看论文/文档时需要同时查看图表和文字的痛点。

用法:
    python main.py

快捷键:
    Ctrl + Shift + X  —— 触发截图
    拖拽选择区域       —— 选定要固定的屏幕区域
    Escape             —— 取消截图

固定窗口操作:
    拖拽               —— 移动位置
    右键菜单           —— 复制 / 保存 / 透明度 / 关闭
    Ctrl + 滚轮        —— 缩放图片
"""

from screenpin.app import ScreenPinApp


def main():
    app = ScreenPinApp()
    app.run()


if __name__ == '__main__':
    main()
