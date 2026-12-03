import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from receipt_matcher import Attempt, ReceiptMatcher

def attempt(): return Attempt('请求1',7,10,10157,100.0)
def event(sequence=11,spell=10157,kind=8): return {'status':'EVENT','sequence':sequence,'spellID':spell,'kind':kind}

def test_matching_spell_event_remains_uncorrelated():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert not matcher.observe(7,[event(sequence=10),event(spell=22783)],True,True)
    result=matcher.observe(7,[event()],True,True)
    assert result[0]['status']=='OBSERVED_UNCORRELATED' and matcher.state=='AMBIGUOUS'
    assert not matcher.begin(attempt())

def test_gap_manual_and_session_change_block_request_matching():
    for session,continuity,manual in ((8,True,True),(7,False,True),(7,True,None),(7,True,False)):
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        assert matcher.observe(session,[event()],continuity,manual)==[]
        assert matcher.state=='AMBIGUOUS'
