import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from receipt_matcher import Attempt, ObservationInterpretation, ReceiptMatcher, interpret_observation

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

def test_other_spell_waits_for_exact_terminal_without_erasing_matched_start():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    assert matcher.observe(7,[event(12,spell=22783,token=6)],True,True,2,12)==[]
    assert matcher.state=='PENDING' and matcher.foreign_cast_observed
    result=matcher.observe(7,[event(13,kind=8)],True,True,2,13)
    assert matcher.state=='SUCCEEDED' and result[0]['castToken']==5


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


def test_manual_other_spell_then_requested_failed_terminal_matches_logged_case():
    matcher=ReceiptMatcher(); assert matcher.begin(Attempt('日志复现',7,1082,20271,100))
    result=matcher.observe(7,[event(1083,1152,3,748),event(1084,1152,8,748),
                              event(1085,20271,9,749)],True,True,2,1085)
    assert matcher.state=='FAILED'
    assert result[0]['spellID']==20271 and result[0]['status']=='OBSERVED_FAILED'
    assert matcher.foreign_cast_observed

def test_foreign_cast_without_requested_terminal_is_never_a_receipt():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event(11,1152,3,748),event(12,1152,8,748)],True,True,2,12)==[]
    assert matcher.state=='PENDING' and matcher.foreign_cast_observed
    matcher.reset(); assert not matcher.foreign_cast_observed

def test_shared_public_token_between_spells_stays_ambiguous():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    matcher.observe(7,[event(11,1152,3,5),event(12,10157,9,5)],True,True,2,12)
    assert matcher.state=='AMBIGUOUS' and matcher.failure_code=='PUBLIC_CAST_IDENTITY_CONFLICT'


def test_empty_poll_retains_last_foreign_event_evidence_and_late_failure():
    matcher=ReceiptMatcher(); assert matcher.begin(Attempt('晚到',7,2019,20116,100))
    matcher.observe(7,[event(2020,20600,3,1359),event(2021,20600,8,1359)],True,True,2,2021)
    before=matcher.diagnostic_fields()['receipt_observed_events']
    matcher.observe(7,[],True,True,2,2021)
    assert matcher.diagnostic_fields()['receipt_observed_events']==before
    result=matcher.observe(7,[event(2022,20116,9,1360)],True,True,2,2022)
    assert matcher.state=='FAILED' and result[0]['spellID']==20116


def test_unstarted_failure_after_manual_change_or_late_window_is_not_old_receipt():
    for clear,now in ((False,100.1),(True,125.0)):
        matcher=ReceiptMatcher();assert matcher.begin(attempt())
        assert matcher.observe(7,[event(11,kind=9)],True,True,2,11,
            unstarted_terminal_allowed=clear,observed_at=now)==[]
        assert matcher.state=='AMBIGUOUS' and matcher.failure_code=='UNSTARTED_TERMINAL_UNATTRIBUTABLE'

def test_known_cast_identity_still_matches_late_terminal_during_other_manual_input():
    matcher=ReceiptMatcher();assert matcher.begin(attempt())
    matcher.observe(7,[event(11)],True,True,2,11,observed_at=100.1)
    result=matcher.observe(7,[event(12,kind=8)],True,True,2,12,
        unstarted_terminal_allowed=False,observed_at=125.0)
    assert matcher.state=='SUCCEEDED' and result[0]['castToken']==5


def test_interpret_observation_is_pure_and_exposes_unified_fields():
    matcher=ReceiptMatcher(); assert matcher.begin(attempt())
    assert matcher.observe(7,[event()],True,True,2,11)==[]
    matches=matcher.observe(7,[event(11),event(12,kind=8)],True,True,2,12)
    state=(matcher.state,matcher.pending,matcher.cast_token,matcher.last_sequence)
    detail=interpret_observation(matches,matcher)
    assert detail==ObservationInterpretation(
        terminal='SUCCEEDED',basis='MATCHED_CASTGUID_TERMINAL',
        ambiguous_reason=None,resolved_request_id='请求1',observed=matches[-1],reason=None)
    assert (matcher.state,matcher.pending,matcher.cast_token,matcher.last_sequence)==state
    assert len(matches)==1 and matches[-1]['sequence']==12


def test_interpret_observation_separates_failed_ambiguous_and_pending():
    failed=ReceiptMatcher(); assert failed.begin(attempt())
    matches=failed.observe(7,[event(11),event(12,kind=10)],True,True,2,12)
    detail=interpret_observation(matches,failed)
    assert detail.terminal=='FAILED' and detail.basis=='MATCHED_CASTGUID_TERMINAL'
    assert detail.resolved_request_id=='请求1' and detail.observed==matches[-1]
    assert interpret_observation([],failed).terminal is None  # 已结清后不再重复产出终态

    ambiguous=ReceiptMatcher(); assert ambiguous.begin(attempt())
    ambiguous.observe(8,[event()],True,True,2,11)
    detail=interpret_observation([],ambiguous)
    assert detail.terminal is None and detail.ambiguous_reason=='SESSION_MISMATCH'
    assert detail.resolved_request_id is None and detail.observed is None

    pending=ReceiptMatcher(); assert pending.begin(attempt())
    assert interpret_observation([],pending)==ObservationInterpretation(reason='等待公开施法事件')
