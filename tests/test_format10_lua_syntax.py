from pathlib import Path

from lupa.lua51 import LuaRuntime


def test_format10_addon_sources_parse_as_lua51():
    root=Path(__file__).resolve().parents[1]/"Tactic Echo Forever"
    sources=sorted(root.glob("*.lua"))
    assert sources
    runtime=LuaRuntime(unpack_returned_tuples=True)
    for source in sources:
        try:
            runtime.execute("assert(loadstring(...))",source.read_text(encoding="utf-8"))
        except Exception as exc:
            raise AssertionError(f"Lua 5.1 语法错误：{source.name}：{exc}") from exc
