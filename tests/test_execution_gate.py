import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from execution_gate import Candidate, Gates, ExecutionGate, Phase

def sample(tick=1,stamp=10): return Candidate(1,tick,stamp,10157,17,True,True)
def gates(**changes):
    values={'foreground':True,'input_clear':True,'player_ready':True,'protocol_valid':True}; values.update(changes); return Gates(**values)

def test_every_gate_requires_explicit_true_and_fresh_frame():
    engine=ExecutionGate(); engine.start()
    for name in ('foreground','input_clear','player_ready','protocol_valid'):
        assert not engine.offer(sample(),gates(**{name:None}),10.1)
    assert not engine.offer(sample(),gates(),10.6)
    assert engine.offer(sample(),gates(),10.1)
    assert not engine.offer(sample(2),gates(),10.2)

def test_only_matching_receipt_releases_pending_and_same_frame_cannot_repeat():
    engine=ExecutionGate(); engine.start(); assert engine.offer(sample(),gates(),10.1)
    assert not engine.receipt(10157,(1,2),True)
    assert not engine.receipt(22783,(1,1),True)
    assert engine.receipt(10157,(1,1),False)
    assert not engine.offer(sample(),gates(),10.2)
    assert engine.offer(sample(2),gates(),10.2)
    engine.uncertain('部分输入未知'); assert engine.phase==Phase.LOCKED

def test_format10_frame_identity_uses_full_width_fields():
    engine=ExecutionGate(); engine.start()
    candidate=Candidate(1531727484,0xffffffff,10.0,10157,17,True,True)
    assert engine.offer(candidate,gates(),10.1)
