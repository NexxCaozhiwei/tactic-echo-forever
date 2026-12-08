import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from receipt_matcher import Attempt, ReceiptMatcher

def attempt(): return Attempt('请求1',7,10,10157,100.0)

def test_auto_attack_success_does_not_require_spell_start():
    matcher=ReceiptMatcher(); assert matcher.begin(Attempt('攻击',7,14,6603,100.0))
    result=matcher.observe(7,[event(15,spell=6603,kind=8,token=9)],True,True,2,15)
    assert matcher.state=='SUCCEEDED'
    assert result[0]['basis']=='AUTO_ATTACK_PUBLIC_SUCCESS'
    assert matcher.observe(7,[event(15,spell=6603,kind=8,token=9)],True,True,2,15)==[]

def test_ordinary_spell_success_still_requires_start():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event(11,kind=8)],True,True,2,11)==[]
    assert matcher.state=='AMBIGUOUS'
def event(sequence=11,spell=10157,kind=3,token=5):
    return {'status':'EVENT','sequence':sequence,'spellID':spell,'kind':kind,'castToken':token}

def test_same_public_cast_identity_links_start_and_success_once():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    assert matcher.state=='PENDING' and matcher.cast_token==5
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    result=matcher.observe(7,[event(11),event(12,kind=8)],True,True,2,12)
    assert result==[{'request_id':'请求1','sequence':12,'spellID':10157,'castToken':5,
                     'kind':8,'status':'OBSERVED_SUCCEEDED','basis':'MATCHED_CASTGUID_TERMINAL'}]
    assert matcher.state=='SUCCEEDED'
    assert matcher.observe(7,[event(11),event(12,kind=8)],True,True,2,12)==[]

def test_exact_failed_identity_is_not_reported_as_success():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    result=matcher.observe(7,[event(11),event(12,kind=10)],True,True,2,12)
    assert result[0]['status']=='OBSERVED_FAILED' and matcher.state=='FAILED'

def test_terminal_without_a_start_has_specific_code_and_bounded_public_evidence():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    terminal=event(11,kind=8,token=9)
    assert matcher.observe(7,[terminal],True,True,2,11)==[]
    assert matcher.state=='AMBIGUOUS'
    detail=matcher.diagnostic_fields()
    assert detail=={
        'receipt_failure_code':'TERMINAL_WITHOUT_MATCHED_START',
        'receipt_event_baseline':10,
        'receipt_event_last_sequence':11,
        'receipt_expected_spell_id':10157,
        'receipt_start_cast_token':None,
        'receipt_observed_events':[{'sequence':11,'kind':8,'spellID':10157,'castToken':9}],
    }

def test_unique_same_spell_public_failure_without_start_is_a_failure_not_success():
    for kind in (9,11):
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        result=matcher.observe(7,[event(11,kind=kind,token=9)],True,True,2,11)
        assert result==[{'request_id':'请求1','sequence':11,'spellID':10157,'castToken':9,
                         'kind':kind,'status':'OBSERVED_FAILED',
                         'basis':'PUBLIC_FAILED_TERMINAL_WITHOUT_START'}]
        assert matcher.state=='FAILED' and matcher.cast_token is None
        assert '不推进 APL' in matcher.reason

def test_failure_without_start_requires_exact_spell_single_contiguous_event_and_clear_input():
    cases=(
        (7,[event(12,kind=9)],True,'EVENT_RING_GAP',12),
        (7,[event(11,kind=9)],False,'MANUAL_INPUT_CHANGED',11),
    )
    for session,events,manual,code,latest in cases:
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        assert matcher.observe(session,events,True,manual,2,latest)==[]
        assert matcher.state=='AMBIGUOUS' and matcher.failure_code==code

def test_terminal_spell_and_cast_identity_mismatches_are_separated():
    cases=((event(12,kind=8,token=6),'TERMINAL_CAST_GUID_MISMATCH'),
           (event(12,spell=22783,kind=8,token=5),'TERMINAL_SPELL_ID_MISMATCH'))
    for terminal,code in cases:
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        assert matcher.observe(7,[event()],True,True,2,11)==[]
        assert matcher.observe(7,[event(),terminal],True,True,2,12)==[]
        assert matcher.failure_code==code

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

def test_ambiguous_diagnostic_separates_session_continuity_and_manual_input():
    cases=((8,True,True,2,'SESSION_MISMATCH'),
           (7,None,True,2,'EVENT_CONTINUITY_UNKNOWN'),
           (7,True,False,2,'MANUAL_INPUT_CHANGED'),
           (7,True,True,1,'CASTGUID_VERSION_UNSUPPORTED'))
    for session,continuity,manual,version,code in cases:
        matcher=ReceiptMatcher(); assert matcher.begin(attempt())
        matcher.observe(session,[event()],continuity,manual,version,11)
        assert matcher.state=='AMBIGUOUS' and matcher.failure_code==code

def test_unrelated_quiet_failure_does_not_hide_requested_failure():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    result=matcher.observe(7,[event(11,spell=20415,kind=11),event(12,kind=9)],True,True,2,12)
    assert matcher.state=='FAILED' and len(result)==1
    assert result[0]['spellID']==10157

def test_unrelated_failure_alone_waits_for_requested_receipt():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event(11,spell=20415,kind=11)],True,True,2,11)==[]
    assert matcher.state=='PENDING' and matcher.last_sequence==11
