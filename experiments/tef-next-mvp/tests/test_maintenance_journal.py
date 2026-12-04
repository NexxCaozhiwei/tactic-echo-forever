from pathlib import Path
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from maintenance_journal import PendingJournal

def test_sealed_identity_survives_new_instance_and_requires_explicit_clear(tmp_path):
    path=tmp_path/'pending.json'; a=PendingJournal(path)
    decision=SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=10.0)
    assert a.seal(decision) and a.exists()
    b=PendingJournal(path); assert b.exists() and not b.seal(decision)
    assert b.clear() and not a.exists()

def test_failed_write_cannot_be_mistaken_for_a_clean_state(tmp_path):
    path=tmp_path/'pending.json'; a=PendingJournal(path)
    decision=SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=float('nan'))
    assert not a.seal(decision) and a.exists()

def test_fsync_failure_preserves_exclusive_lock_across_instances(tmp_path,monkeypatch):
    import maintenance_journal
    path=tmp_path/'pending.json'; a=PendingJournal(path)
    decision=SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=10.0)
    def fail(_): raise OSError('模拟落盘失败')
    monkeypatch.setattr(maintenance_journal.os,'fsync',fail)
    assert not a.seal(decision) and a.exists()
    assert not PendingJournal(path).seal(decision)
