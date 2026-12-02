from types import SimpleNamespace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from main import Monitor


def test_location_button_queues_search_and_exits_hud_edit_mode():
    monitor = Monitor.__new__(Monitor)
    events = []
    monitor.editing = True
    monitor.edit_button = SimpleNamespace(config=lambda **kw: events.append(kw))
    monitor.native_style = lambda: events.append("style")
    monitor.fresh = SimpleNamespace(reset=lambda: events.append("reset"))
    monitor.store = SimpleNamespace(invalidate=lambda *args: events.append(args))
    monitor.location_status = SimpleNamespace(set=lambda value: events.append(value))
    monitor.log = SimpleNamespace(write=lambda *args,**kw: events.append((args,kw)))
    monitor.next_locate_at = 100
    monitor.request_location()
    assert monitor.locate_requested and monitor.next_locate_at == 0
    assert not monitor.editing
    assert {"text":"查看／编辑 HUD"} in events
    assert "reset" in events
    assert any(isinstance(value,str) and "切回游戏" in value for value in events)
    monitor.request_location()
    assert events.count("style") == 1
