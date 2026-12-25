import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from protocol_layout import REGIONS, validate_layout

def test_complete_layout_and_negative_overlap():
    assert validate_layout()
    damaged=list(REGIONS); name,start,end=damaged[1]; damaged[1]=(name,start-1,end)
    with pytest.raises(ValueError): validate_layout(damaged)

def test_layout_matches_sender_and_receiver_contract():
    root=Path(__file__).resolve().parents[1]
    core=(root/'archive/tef-next-mvp-history/TEF_State_Lab/Core.lua').read_text(encoding='utf-8')
    decoder=(root/'tek_lab/protocol.py').read_text(encoding='utf-8')
    assert 'frame:SetSize(cell*32, cell*54)' in core
    assert 'for i = 1, 1728 do' in core
    assert 'range(1184,1664)' in decoder and 'range(1696,1710)' in decoder
    assert 'start=1664,count=32' in decoder
