import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'experiments/tef-next-mvp/tek_next')]
sys.path.insert(0, str(Path(__file__).parent))

from dispatch_outcome import (
    INPUT_ACCEPTED_GAME_PENDING,
    INPUT_EXCEPTION_UNKNOWN,
    INPUT_NOT_CALLED,
    INPUT_PARTIAL_UNKNOWN,
    classify_dispatch_result,
)
from dispatch_records import (
    persist_before_input_call,
    persist_input_outcome,
    persist_receipt_resolution,
    settle_not_called_attempt,
)
from maintenance_dispatch import SingleAttempt, attempt_once
from maintenance_journal import PendingJournal


def _dispatch_fixture(result=None, error=None):
    from test_maintenance_dispatch import data

    config, fields, actions = data()
    fields['动作目录'] = actions
    fields['采集帧身份']['bounds'] = (0, 0, 100, 100)
    config['rows'][1].pop('strategies', None)
    run = SingleAttempt()
    assert run.arm_priority(config['rows'], 'MAGE')

    class Dispatcher:
        calls = 0

        def dispatch(self, plan):
            self.calls += 1
            if error is not None:
                raise error
            return result

    class Protection:
        def __init__(self):
            self.dispatcher = Dispatcher()
            self.permit = object()

        def preflight(self, binding): return self.permit, '通过'
        def observe_frame(self, *args, **kwargs): return True
        def recheck(self, permit): return True, '通过'

    return run, fields, actions, Protection()


@pytest.mark.parametrize('result,error,expected', [
    (SimpleNamespace(sent=True, reason='input_sent'), None, INPUT_ACCEPTED_GAME_PENDING),
    (SimpleNamespace(sent=False, reason='sendinput_partial:1:2'), None, INPUT_PARTIAL_UNKNOWN),
    (None, OSError('模拟接口异常'), INPUT_EXCEPTION_UNKNOWN),
])
def test_attempt_once_records_interface_category_without_claiming_game_success(result, error, expected):
    run, fields, actions, protection = _dispatch_fixture(result, error)
    outcomes = []
    sent, reason = attempt_once(
        run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
        before_send=lambda _: True,
        after_input_call=lambda outcome, detail: outcomes.append((outcome, detail)) or True,
    )
    assert outcomes and outcomes[0][0] == expected
    assert run.external_call_started and run.input_outcome == expected
    assert run.input_outcome_persisted is True
    assert protection.dispatcher.calls == 1
    if expected == INPUT_ACCEPTED_GAME_PENDING:
        assert sent is True and '公开回执' in reason and '成功' not in reason
    else:
        assert sent is False


def test_pre_input_record_failure_never_calls_dispatcher():
    run, fields, actions, protection = _dispatch_fixture(SimpleNamespace(sent=True, reason='input_sent'))
    sent, reason = attempt_once(
        run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
        before_send=lambda _: False,
    )
    assert sent is False and '输入调用前' in reason
    assert protection.dispatcher.calls == 0
    assert run.external_call_started is False
    assert run.input_outcome == INPUT_NOT_CALLED
    assert run.persistence_failure is True


def test_missing_input_boundary_callbacks_fail_closed_and_remain_diagnostic():
    run, fields, actions, protection = _dispatch_fixture(SimpleNamespace(sent=True, reason='input_sent'))
    sent, reason = attempt_once(
        run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
    )
    assert sent is False and '持久记录回调' in reason
    assert protection.dispatcher.calls == 0 and run.external_call_started is False

    run, fields, actions, protection = _dispatch_fixture(SimpleNamespace(sent=True, reason='input_sent'))
    sent, reason = attempt_once(
        run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
        before_send=lambda _: True,
    )
    assert sent is True and protection.dispatcher.calls == 1
    assert run.persistence_failure is True and run.input_outcome_persisted is None
    assert '回调缺失' in reason


def test_input_calling_marker_is_required_for_all_callers(tmp_path):
    journal = PendingJournal(tmp_path / 'pending.json')
    decision = SimpleNamespace(spell_id=1, row_index=1, token=1, session=1, tick=1,
        observed_at=1.0, control_revision=1, source='priority', event_baseline=1)
    assert journal.seal(decision, 'request')
    original = journal.mark_input_calling
    journal.mark_input_calling = lambda request_id: False

    class Audit:
        events = []
        def write(self, name, **fields): self.events.append((name, fields)); return True

    audit = Audit()
    assert not persist_before_input_call(journal, audit, 'request', '普通_APL')
    assert audit.events == []
    journal.mark_input_calling = original


def test_not_called_record_can_be_settled_but_unknown_input_cannot(tmp_path):
    journal = PendingJournal(tmp_path / 'pending.json')
    decision = SimpleNamespace(spell_id=1, row_index=1, token=1, session=1, tick=1,
        observed_at=1.0, control_revision=1, source='sequence', event_baseline=1)
    run = SimpleNamespace(attempted=True, external_call_started=False)
    assert journal.seal(decision, 'request')
    assert journal.mark_input_calling('request')
    assert settle_not_called_attempt(run, journal, 'request', '当前执行栈确认未调用')
    assert journal.state() == 'CLEAR'
    assert journal.snapshot()['state'] == 'CLEAR'

    assert journal.seal(decision, 'request-2')
    assert journal.mark_input_calling('request-2')
    assert journal.mark_input_outcome('request-2', INPUT_ACCEPTED_GAME_PENDING, 'input_sent')
    assert journal.state() == 'INPUT_UNKNOWN'
    assert journal.snapshot()['input_outcome'] == INPUT_ACCEPTED_GAME_PENDING
    assert not settle_not_called_attempt(run, journal, 'request-2', '不得伪称未调用')
    restarted = PendingJournal(journal.path)
    assert restarted.exists() and restarted.state() == 'INPUT_UNKNOWN'
    assert restarted.snapshot()['request_id'] == 'request-2'
    assert restarted.snapshot()['input_outcome'] == INPUT_ACCEPTED_GAME_PENDING


def test_receipt_log_failure_and_journal_failure_never_authorize_progress():
    class Journal:
        def __init__(self, result): self.result = result; self.calls = 0
        def resolve(self, *args): self.calls += 1; return self.result

    class Audit:
        def __init__(self, result): self.result = result; self.events = []
        def write(self, name, **fields): self.events.append((name, fields)); return self.result

    receipt = {'status': 'OBSERVED_SUCCEEDED', 'sequence': 3, 'spellID': 1, 'castToken': 7, 'kind': 8}
    failed_log_journal = Journal(True)
    assert not persist_receipt_resolution(failed_log_journal, Audit(False), 'request',
        'SUCCEEDED', receipt, 'apl_receipt_resolved')
    assert failed_log_journal.calls == 0

    failed_journal = Journal(False)
    audit = Audit(True)
    assert not persist_receipt_resolution(failed_journal, audit, 'request',
        'SUCCEEDED', receipt, 'group_receipt_resolved')
    assert failed_journal.calls == 1
    assert audit.events[0][1]['receipt'] == receipt


def test_input_outcome_storage_failure_does_not_erase_review_lock(tmp_path):
    journal = PendingJournal(tmp_path / 'pending.json')
    decision = SimpleNamespace(spell_id=1, row_index=1, token=1, session=1, tick=1,
        observed_at=1.0, control_revision=1, source='priority', event_baseline=1)
    assert journal.seal(decision, 'request') and journal.mark_input_calling('request')
    journal._replace = lambda data: False

    class Audit:
        def __init__(self): self.events = []
        def write(self, name, **fields): self.events.append((name, fields)); return True

    audit = Audit()
    assert not persist_input_outcome(journal, audit, 'request', 'input_outcome',
        INPUT_ACCEPTED_GAME_PENDING, 'input_sent')
    assert journal.state() == 'INPUT_CALLING'
    assert journal.exists()
    assert audit.events[0][1]['game_result'] == 'WAITING_PUBLIC_RECEIPT'


def test_dispatch_result_classifier_does_not_merge_partial_with_exception():
    assert classify_dispatch_result(SimpleNamespace(sent=False, reason='sendinput_partial:1:2'))[0] == INPUT_PARTIAL_UNKNOWN
    assert classify_dispatch_result(error=OSError('lost'))[0] == INPUT_EXCEPTION_UNKNOWN
