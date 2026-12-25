"""验证真实 Tk 控件在高缩放与小窗口下仍能显示全部光环。"""
from pathlib import Path
import sys
import tkinter as tk

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from main import (HUD_FONT_DEFAULT, create_hud_text, set_hud_text, set_hud_font_size,
                  load_hud_font_size, save_hud_font_size, edit_preview_text)
from protocol import describe
from test_runtime import runtime, snapshot


@pytest.fixture(scope="module")
def root(tk_session):
    old_scaling=tk_session.tk.call('tk','scaling')
    root = tk.Toplevel(tk_session)
    try:
        yield root
    finally:
        root.destroy(); tk_session.tk.call('tk','scaling',old_scaling)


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


def test_font_setting_persists_and_rejects_invalid_values(tmp_path):
    path = tmp_path / "data" / "hud-settings.json"
    assert load_hud_font_size(path) == (HUD_FONT_DEFAULT, "")
    save_hud_font_size(path, 20)
    assert load_hud_font_size(path) == (20, "")
    with pytest.raises(ValueError):
        save_hud_font_size(path, 25)
    assert load_hud_font_size(path) == (20, "")
    path.write_text('{"font_size": true}', encoding="utf-8")
    assert load_hud_font_size(path)[0] == HUD_FONT_DEFAULT
    path.write_text('{', encoding="utf-8")
    assert load_hud_font_size(path)[0] == HUD_FONT_DEFAULT


def test_font_change_keeps_bottom_and_text(root):
    try:
        root.geometry("400x200+0+0")
        text = create_hud_text(root, 12)
        content = "\n".join(f"光环 {i}" for i in range(80))
        set_hud_text(text, content)
        root.update()
        text.yview_moveto(1.0)
        root.update()
        set_hud_font_size(text, 20)
        root.update()
        assert text.yview()[1] == 1.0
        assert "光环 79" in text.get("1.0", "end")
        assert "-20" in str(text.cget("font"))
    finally:
        for child in root.winfo_children():
            child.destroy()


def test_edit_preview_preserves_snapshot_and_mouse_wheel_scrolls(root):
    try:
        root.geometry("400x200+0+0")
        text=create_hud_text(root)
        content="\n".join(f"技能 {i}｜状态：可观察" for i in range(100))
        preview=edit_preview_text(content)
        assert "观察已暂停" in preview and "不代表当前状态" in preview
        set_hud_text(text,preview); root.update()
        before=text.yview()[0]
        text.event_generate("<MouseWheel>",delta=-120); root.update()
        assert text.yview()[0]>before
        text.yview_moveto(1.0); root.update()
        assert "技能 99" in text.get("1.0","end") and text.yview()[1]==1.0
        assert "暂无" in edit_preview_text("")
    finally:
        for child in root.winfo_children(): child.destroy()
