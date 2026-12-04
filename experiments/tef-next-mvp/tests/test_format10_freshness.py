import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_freshness import FrameFreshness

def test_session_revision_duplicates_and_replay_fail_closed():
    model=FrameFreshness(timeout=1.0)
    def frame(seq,session=1,revision=1): return SimpleNamespace(session=session,sequence=seq,revision=revision)
    assert model.accept(frame(10),5)=='WAITING'
    assert model.accept(frame(11),5.1)=='VALID'
    assert model.accept(frame(11),5.5)=='VALID'
    assert model.accept(frame(11),6.2)=='STALE'
    assert model.accept(frame(10),6.3)=='REPLAY'
    assert model.accept(frame(12),6.4)=='WAITING'
    assert model.accept(frame(13,revision=2),6.5)=='WAITING'
    assert model.accept(frame(14,revision=2),6.6)=='VALID'
    assert model.accept(frame(1,session=2,revision=2),6.7)=='WAITING'

def test_reconnection_requires_two_new_frames():
    model=FrameFreshness(timeout=1.0)
    frame=lambda n:SimpleNamespace(session=1,sequence=n,revision=1)
    assert model.accept(frame(1),1)=='WAITING'
    assert model.accept(frame(2),1.1)=='VALID'
    assert model.accept(frame(3),3)=='WAITING'
    assert model.accept(frame(4),3.1)=='VALID'
