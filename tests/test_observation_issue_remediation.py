"""R1 观察失效归一与分层回归：正常等待不入库、动态秒数不拆条、持续失效才记问题。

纯离线合成事件，不连接真实输入器、不改任何保护判据。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_lab'))

from issue_collector import (
    IssueCollector, classify_event, classify_observation_state,
    normalize_observation_reason, observation_ingestable,
    OBS_PERSISTENT_SECONDS, OBS_STATE_CLASS_WAITING, OBS_STATE_CLASS_TRANSIENT,
    OBS_STATE_CLASS_PERSISTENT, OBS_STATE_CLASS_FAULT,
)


def test_dynamic_age_seconds_normalize_to_one_reason():
    a = 'WGC未产生新帧；最近一帧已过期 1.027 秒'
    b = 'WGC未产生新帧；最近一帧已过期 1.711 秒'
    c = 'WGC未产生新帧；最近一帧已过期 12.340 秒'
    assert normalize_observation_reason(a) == normalize_observation_reason(b) == normalize_observation_reason(c)
    assert '<N> 秒' in normalize_observation_reason(a)
    # 非动态文本保持不变
    fixed = 'Format 10 读取失败：格式10协议头或显示变换无法唯一确认'
    assert normalize_observation_reason(fixed) == fixed


def test_dynamic_reason_ingests_as_single_issue(tmp_path):
    c = IssueCollector(tmp_path / 'issues.json')
    for age in ('1.027', '1.711', '12.340'):
        c.ingest({'event': 'observation_invalid', 'observation_state_class': OBS_STATE_CLASS_PERSISTENT,
                  'reason': f'WGC未产生新帧；最近一帧已过期 {age} 秒', 'time_utc': '2026-12-10T11:18:28Z'})
    issues = c.snapshot()['issues']
    assert len(issues) == 1
    assert issues[0]['category'] == 'OBSERVATION'
    assert '<N> 秒' in issues[0]['reason']


def test_waiting_and_transient_states_are_not_ingestable():
    assert not observation_ingestable(classify_observation_state('VALID', '有效'))
    assert not observation_ingestable(classify_observation_state('OBSERVING', ''))
    assert not observation_ingestable(classify_observation_state('DISCONNECTED', '等待观察'))
    assert not observation_ingestable(classify_observation_state('STALE', '最近一帧已过期 0.344 秒', elapsed=1.0))
    assert not observation_ingestable(classify_observation_state('INVALID', '协议头无法唯一确认', elapsed=3.0))


def test_persistent_and_fault_states_are_ingestable():
    assert observation_ingestable(classify_observation_state('STALE', '过期', elapsed=OBS_PERSISTENT_SECONDS))
    assert observation_ingestable(classify_observation_state('INVALID', '过期', elapsed=OBS_PERSISTENT_SECONDS + 1))
    assert classify_observation_state('INVALID', '解码器异常 Traceback', has_stack=True) == OBS_STATE_CLASS_FAULT


def test_classify_event_rejects_waiting_and_promotes_fault():
    assert classify_event({'event': 'observation_invalid', 'observation_state_class': OBS_STATE_CLASS_WAITING,
                           'reason': '游戏不在前台'}) is None
    assert classify_event({'event': 'observation_invalid', 'observation_state_class': OBS_STATE_CLASS_TRANSIENT,
                           'reason': '最近一帧已过期 0.344 秒'}) is None
    category, severity, reason = classify_event({'event': 'observation_invalid',
        'observation_state_class': OBS_STATE_CLASS_FAULT, 'reason': '解码器异常'})
    assert (category, severity) == ('OBSERVATION', 'ERROR')
    assert reason == '解码器异常'


def test_stale_then_recover_produces_no_issue(tmp_path):
    """合成 STALE→恢复序列：短暂失效不进问题库，问题数保持为零。"""
    c = IssueCollector(tmp_path / 'issues.json')
    for elapsed in (0.5, 1.0, 2.0):
        state_class = classify_observation_state('STALE', '最近一帧已过期 0.344 秒', elapsed=elapsed)
        if observation_ingestable(state_class):
            c.ingest({'event': 'observation_invalid', 'observation_state_class': state_class,
                      'reason': '最近一帧已过期 0.344 秒'})
    assert c.counts() == (0, 0)


def test_until_threshold_no_issue_then_persistent_creates_one(tmp_path):
    c = IssueCollector(tmp_path / 'issues.json')
    reason = 'WGC未产生新帧；最近一帧已过期 9.900 秒'
    below = classify_observation_state('STALE', reason, elapsed=OBS_PERSISTENT_SECONDS - 0.1)
    assert not observation_ingestable(below)
    above = classify_observation_state('STALE', reason, elapsed=OBS_PERSISTENT_SECONDS + 0.1)
    assert observation_ingestable(above)
    c.ingest({'event': 'observation_invalid', 'observation_state_class': above, 'reason': reason})
    assert c.counts() == (1, 1)
