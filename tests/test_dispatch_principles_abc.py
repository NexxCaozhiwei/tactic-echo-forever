"""派发原则 A/B/C 整改回归：推荐与派发同口径、发键节流、输入异常保护按钮态一致。"""
import copy
import json
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab'), str(root / 'tests')]
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_outside_combat_filter_shared_by_dispatch_and_hud():
    from maintenance_dispatch import outside_combat_priority_rows
    from hud_recommendation import HudRecommendation
    from test_maintenance_dispatch import data

    _, fields, actions = data()
    fields['战斗'] = 0
    second = {'kind': 'spell', 'id': 10220, 'key': 7, 'binding': '3', 'learned': True,
              'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                               'cooldown_ready': True}}
    fields['动作目录'] = actions + [second]
    fields['当前精确技能资格'] = {10157: True, 10220: True}
    rows = {1: {'spellID': 10157, 'enabled': True},
            2: {'spellID': 10220, 'enabled': True, 'behavior': {'outsideCombat': True}}}
    active, mapping, narrowed = outside_combat_priority_rows(rows, fields, False)
    assert narrowed and list(active) == [1]
    assert active[1]['spellID'] == 10220 and mapping[1] == 2
    from trigger_policy import TriggerPolicyState
    namespace = ('MAGE', 'single', 'apl')
    report = HudRecommendation().refresh(fields, fields['观察帧时间'], 'ctx', rows, {},
                                         TriggerPolicyState(), namespace, outside_combat_allowed=False)
    assert report['candidate']['spellID'] == 10220
    report_pull = HudRecommendation().refresh(fields, fields['观察帧时间'], 'ctx2', rows, {},
                                              TriggerPolicyState(), namespace, outside_combat_allowed=True)
    assert report_pull['candidate']['spellID'] == 10157
    active_all, _, narrowed_pull = outside_combat_priority_rows(rows, fields, True)
    assert not narrowed_pull and len(active_all) == 2


def test_hud_status_overlay_distinguishes_paused_from_dispatch(app):
    from qt_prototype.hud import ObservationHud

    hud = ObservationHud()
    hud.set_recommendation(QIcon(), '神圣打击', attack=True)
    hud.set_control_state('unknown', True, lamp='dispatch')
    assert hud.marquee_active() is True
    assert hud.diagnostic_state()['推荐状态'] is None
    hud.set_recommendation_status('脱战暂停')
    assert hud.marquee_active() is False
    assert hud.diagnostic_state()['推荐状态'] == '脱战暂停'
    hud.set_recommendation_status(None)
    assert hud.marquee_active() is True


def test_post_cast_min_interval_blocks_before_input_preflight():
    from maintenance_dispatch import SingleAttempt
    from test_maintenance_dispatch import data, attempt_once

    config, fields, actions = data()
    run = SingleAttempt()
    assert run.arm(config, 'MAGE')

    class Protection:
        def __init__(self):
            self.calls = 0
        def preflight(self, binding):
            self.calls += 1
            return None, '测试阻断，不调用输入器'

    protection = Protection()
    result, reason = attempt_once(run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
        last_input_call_at=9.0, min_cast_interval=1.5)
    assert result is None and protection.calls == 0
    assert '施放后最小间隔抑制' in reason and '发键节流' in run.diagnostic['stage']

    result, reason = attempt_once(run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
        last_input_call_at=8.5, min_cast_interval=1.5)
    assert result is None and protection.calls == 1 and '测试阻断' in reason

    result, reason = attempt_once(run, fields, actions, 10.2, protection,
        lambda: ('OBSERVING', '', fields), lambda: 10.2, lambda _: True,
        min_cast_interval=0.0)
    assert result is None and protection.calls == 2 and '测试阻断' in reason


def test_post_cast_min_interval_settings_are_normalized():
    from qt_prototype.app_settings import DEFAULTS, normalize_settings

    assert DEFAULTS['post_cast_min_interval'] == 1.5
    assert normalize_settings({})['post_cast_min_interval'] == 1.5
    for value in (0.0, 0.75, 1.0, 1.5, 2.0, 3.0):
        assert normalize_settings({'post_cast_min_interval': value})['post_cast_min_interval'] == value
    assert normalize_settings({'post_cast_min_interval': -1})['post_cast_min_interval'] == 1.5
    assert normalize_settings({'post_cast_min_interval': 9.0})['post_cast_min_interval'] == 1.5
    assert normalize_settings({'post_cast_min_interval': '1.5'})['post_cast_min_interval'] == 1.5


def test_dispatch_toggle_matches_input_exception_protection(app, tmp_path):
    from qt_prototype.workbench import Workbench
    from maintenance_journal import PendingJournal

    w = Workbench(tmp_path, observe=False)
    w.maintenance_journal = PendingJournal(tmp_path / 'pending.json')
    rows = {1: {'spellID': 10157, 'enabled': True}}
    saved = {'apl': {'custom': {'MAGE': {'single': rows}}},
             'selectedPlans': {'apl': 'single'}, 'enabledPlans': {'apl': {'single': True}}}
    w.workspace.data = copy.deepcopy(saved)
    w.workspace.saved = copy.deepcopy(saved)
    w.current_class = 'MAGE'
    w.selected = ('优先级推荐', 'MAGE:base', 'single', rows)
    w.sync_dispatch_toggle(journal_exists=False)
    assert w.dispatch_toggle.isEnabled()
    w.sync_dispatch_toggle(journal_exists=True)
    assert not w.dispatch_toggle.isEnabled()
    assert '输入异常保护' in w.dispatch_toggle.toolTip()
    assert w._hud_run_state({'state': 'INPUT_UNKNOWN'}) == '输入异常保护'
    # 领域服务仍保持全豁免口径，保护例外在编排层同步按钮态。
    assert w._dispatch_start_readiness()[0] is True
    # 接口已接受、游戏回执未知仍全豁免，不禁用按钮。
    w.maintenance_journal.path.write_text(json.dumps({'version': 2, 'history': [], 'active': {
        'request_id': 'r1', 'status': 'PENDING', 'stage': 'INPUT_UNKNOWN', 'spellID': 10157,
        'source': 'priority', 'input_outcome': 'INTERFACE_ACCEPTED_GAME_PENDING'}}), encoding='utf-8')
    w.maintenance_journal._forget()
    w.sync_dispatch_toggle()
    assert w.dispatch_toggle.isEnabled()
    w.close()
