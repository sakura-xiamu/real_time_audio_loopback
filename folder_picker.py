"""打开系统文件夹选择对话框（本机 Web 服务使用）。"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog


def pick_folder(initial_dir: str | None = None, title: str = "选择录音保存文件夹") -> str | None:
    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass
    root.update()

    start = initial_dir
    if start and os.path.isfile(start):
        start = os.path.dirname(start)
    if not start or not os.path.isdir(start):
        start = os.getcwd()

    path = filedialog.askdirectory(parent=root, initialdir=start, title=title)
    root.destroy()
    return path if path else None
