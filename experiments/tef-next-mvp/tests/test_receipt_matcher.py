import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from receipt_matcher import Attempt, ReceiptMatcher

def attempt(): return Attempt('请求1',7,10,10157,100.0)
def event(sequence=11,spell=10157,kind=3,token=5):
    return {'status':'EVENT','sequence':sequence,'spellID':spell,'kind':kind,'castToken':token}

def test_same_public_cast_identity_links_start_and_success_once():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    assert matcher.state=='PENDING' and matcher.cast_token==5
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    result=matcher.observe(7,[event(11),event(12,kind=8)],True,True,2,12)
    assert result==[{'request_id':'请求1','sequence':12,'spellID':10157,'castToken':5,
                     'kind':8,'status':'OBSERVED_SUCCEEDED'}]
    assert matcher.state=='SUCCEEDED'
    assert matcher.observe(7,[event(11),event(12,kind=8)],True,True,2,12)==[]

def test_exact_failed_identity_is_not_reported_as_success():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    result=matcher.observe(7,[event(11),event(12,kind=10)],True,True,2,12)
    assert result[0]['status']=='OBSERVED_FAILED' and matcher.state=='FAILED'

def test_other_spell_or_other_cast_identity_makes_attempt_ambiguous():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    assert matcher.observe(7,[event(12,spell=22783)],True,True,2,12)==[]
    assert matcher.state=='AMBIGUOUS'

def test_missing_ring_event_gap_or_legacy_identity_blocks_matching():
    cases=((12,[event(12)],2),(11,[event(token=0)],2),(11,[event()],1))
    for latest,events,version in cases:
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        assert matcher.observe(7,events,True,True,version,latest)==[]
        assert matcher.state=='AMBIGUOUS'

def test_manual_interference_session_or_continuity_blocks_matching():
    for session,continuity,manual in ((8,True,True),(7,False,True),(7,True,None),(7,True,False)):
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        assert matcher.observe(session,[event()],continuity,manual,2,11)==[]
        assert matcher.state=='AMBIGUOUS'
