"""隔离 Lua 测试环境：按需注入 Format10Codec 共享调色板，不重复加载。"""
from pathlib import Path

_CODEC_SOURCE = (Path(__file__).resolve().parents[1] / 'Tactic Echo Forever' / 'Format10Codec.lua').read_text(encoding='utf-8')


def ensure_codec(lua):
    lua.execute('lab=lab or {}; if not lab.Format10Codec then assert(loadstring(...))("TEF_Format10_Probe",lab) end', _CODEC_SOURCE)
