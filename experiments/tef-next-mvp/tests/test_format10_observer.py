import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tek_next'),str(root/'tek_lab')]
from format10_observer import Format10Observer
from format10_wire import encode_frame, CELLS

def test_simulation_recognised_but_never_authorises_input():
    obs=Format10Observer()
    a=encode_frame(bytes(CELLS),1,1,1,mode=0,size=1)
    b=encode_frame(bytes(CELLS),1,2,1,mode=0,size=1)
    assert obs.read(a,1,1)[0]=='WAITING'
    state,reason,fields=obs.read(b,1,1.1)
    assert state=='SIMULATED' and fields is None and 'Format 10' in reason

def test_unfinished_live_never_produces_dispatchable_fields():
    obs=Format10Observer()
    obs.read(encode_frame(bytes(CELLS),1,1,1,mode=1,size=1),1,1)
    state,reason,fields=obs.read(encode_frame(bytes(CELLS),1,2,1,mode=1,size=1),1,1.1)
    assert state=='UNSUPPORTED' and fields is None

def test_invalid_frame_clears_freshness():
    obs=Format10Observer(); a=encode_frame(bytes(CELLS),1,1,1,mode=0,size=1)
    obs.read(a,1,1); broken=a.copy(); broken.putpixel((30,0),(255,0,0))
    assert obs.read(broken,1,1.1)[0]=='INVALID'
    assert obs.read(encode_frame(bytes(CELLS),1,2,1,mode=0,size=1),1,1.2)[0]=='WAITING'
