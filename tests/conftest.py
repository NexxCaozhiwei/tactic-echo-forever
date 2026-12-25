"""界面测试共用 Tk 解释器，避免 Windows 上重复创建解释器失效。"""
import tkinter as tk
import pytest

@pytest.fixture(scope='session')
def tk_session():
    root=tk.Tk(); root.withdraw()
    yield root
    root.destroy()
