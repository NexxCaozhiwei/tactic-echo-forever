"""验证真实 Tk 控件在高缩放与小窗口下仍能显示全部光环。"""
from pathlib import Path
import sys
import tkinter as tk

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from main import create_hud_text, set_hud_text
from protocol import describe
from test_runtime import runtime, snapshot


@pytest.fixture(scope="module")
def root():
    root = tk.Tk()
    try:
        yield root
    finally:
        root.destroy()


@pytest.mark.parametrize("scaling", [1.0, 2.5])
def test_all_auras_visible_at_default_size_and_scrollable_when_resized(root, scaling):
    try:
        root.tk.call("tk", "scaling", scaling)
        root.geometry("800x620+0+0")
        text = create_hud_text(root)
        content = describe(snapshot(runtime()))
        set_hud_text(text, content)
        root.update()
        assert text.cget("state") == "disabled"
        assert text.dlineinfo("end-1c") is not None
        assert "400625" in text.get("1.0", "end")
        assert text.yview()[1] == 1.0
        root.geometry("400x200+0+0")
        root.update()
        assert text.yview()[1] < 1.0
        text.yview_moveto(1.0)
        root.update()
        assert text.dlineinfo("end-1c") is not None
        position = text.yview()[0]
        set_hud_text(text, content)
        root.update()
        assert abs(text.yview()[0] - position) < 0.01
        assert text.dlineinfo("end-1c") is not None
    finally:
        for child in root.winfo_children():
            child.destroy()
