"""推荐图标跑马灯边框：仅攻击类技能(6603/5019/75)在绿灯派发中时亮起。

只验证视觉状态与定时器/相位，不触发任何游戏输入，也不放宽任何派发门禁。
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication
from qt_prototype.hud import ObservationHud


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _icon():
    pix = QPixmap(16, 16)
    pix.fill('#335577')
    return QIcon(pix)


def test_marquee_requires_attack_and_dispatch_lamp(app):
    """跑马灯 = 攻击类推荐 AND 绿灯派发；任一不满足即熄灭。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '自动攻击', attack=True)
    assert h.recommendation_attack is True
    assert h.marquee_active() is False  # lamp 默认 off
    h.set_control_state('open', True, lamp='dispatch')
    assert h.marquee_active() is True
    h.set_control_state('open', True, lamp='standby')
    assert h.marquee_active() is False
    h.set_control_state('open', True, lamp='dispatch')
    h.set_recommendation(_icon(), '寒冰箭', attack=False)
    assert h.marquee_active() is False
    h.close()


def test_marquee_timer_starts_stops_with_state(app):
    """定时器只在跑马灯生效时运行，状态移开即停止，避免常态耗电。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '自动攻击', attack=True)
    assert h._marquee_running is False
    h.set_control_state('open', True, lamp='dispatch')
    assert h._marquee_running is True and h.marquee_timer.isActive()
    h.set_control_state('open', True, lamp='standby')
    assert h._marquee_running is False and not h.marquee_timer.isActive()
    h.close()


def test_marquee_phase_advances_and_wraps(app):
    """相位按 tick 单调推进并归一到 [0,1)，不写任何派发状态。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '自动攻击', attack=True)
    h.set_control_state('open', True, lamp='dispatch')
    h._marquee_phase = 0.0
    h._tick_marquee()
    first = h._marquee_phase
    assert 0 < first < 1
    h._tick_marquee()
    assert h._marquee_phase > first
    h._marquee_phase = 0.99
    h._tick_marquee()
    assert 0 <= h._marquee_phase < 1
    assert h.lamp == 'dispatch'  # 相位推进不改灯态
    h.close()


def test_paint_with_marquee_runs_in_all_modes(app):
    """跑马灯生效时三种模式绘制均不抛异常。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '魔杖射击', attack=True)
    h.set_control_state('open', True, lamp='dispatch')
    h.show(); app.processEvents()
    for mode in ObservationHud.SIZES:
        h.set_mode(mode)
        h._tick_marquee()
        app.processEvents()
        assert h.marquee_active() is True
    h.close()


def test_paint_with_status_badge_runs_in_all_modes(app):
    """状态角标灰化时真实 paintEvent 在三种模式下均不抛异常，避免画面冻结在旧橙黄帧。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '寒冰箭', attack=False)
    h.set_recommendation_status('脱战暂停')
    h.show(); app.processEvents()
    for mode in ObservationHud.SIZES:
        h.set_mode(mode)
        h.update(); app.processEvents()
        assert h.recommendation_status == '脱战暂停'
    h.close()


def test_diagnostic_exposes_marquee(app):
    """诊断状态暴露攻击推荐与跑马灯，便于验收不靠肉眼。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '自动射击', attack=True)
    h.set_control_state('open', True, lamp='dispatch')
    diag = h.diagnostic_state()
    assert diag['攻击推荐'] is True and diag['跑马灯'] is True
    h.set_control_state('open', True, lamp='standby')
    assert h.diagnostic_state()['跑马灯'] is False
    h.close()


@pytest.mark.parametrize('sid', [6603, 5019, 75])
def test_hud_sync_marks_attack_recommendation(app, tmp_path, sid):
    """sync_hud 对三种攻击技能都置 attack 标记，其他技能不置。"""
    from qt_prototype.workbench import Workbench

    w = Workbench(tmp_path, observe=False)
    real_hud = w.hud
    called = {}

    class FakeHud:
        def set_recommendation(self, icon, name, attack=False):
            called['attack'] = attack
        def set_details(self, **kw): pass
        def set_snapshot(self, *a): pass
        def set_control_state(self, *a, **k): pass
        def diagnostic_state(self): return {}
        def close(self): return True

    w.hud = FakeHud()
    w.observation_status = 'VALID'
    import time
    w.latest_fields = {'观察帧时间': time.monotonic()}
    w._hud_recommendation_report = lambda f, now: {
        'status': 'CANDIDATE', 'candidate': {'spellID': sid}, 'rows': []}
    w.sync_hud()
    assert called['attack'] is True
    w._hud_recommendation_report = lambda f, now: {
        'status': 'CANDIDATE', 'candidate': {'spellID': 116}, 'rows': []}
    w.sync_hud()
    assert called['attack'] is False
    w.hud = real_hud  # 恢复真实 HUD，避免 close 时 controller.save 访问假体属性
    w.close()


def test_hud_recommendation_stays_fixed_when_candidate_disappears(app, tmp_path):
    """已确认的技能图标/名称在候选消失或帧过期时沿用，不回退职业图标。"""
    from qt_prototype.workbench import Workbench
    import time

    w = Workbench(tmp_path, observe=False)
    real_hud = w.hud
    seen = []

    class FakeHud:
        def set_recommendation(self, icon, name, attack=False):
            seen.append((name, attack))
        def set_details(self, **kw): pass
        def set_snapshot(self, *a): pass
        def set_control_state(self, *a, **k): pass
        def diagnostic_state(self): return {}
        def close(self): return True

    w.hud = FakeHud()
    w.observation_status = 'VALID'
    w.latest_fields = {'观察帧时间': time.monotonic()}
    w.actions = [{'id': 116, 'kind': 'spell', 'name': '寒冰箭'}]
    w.current_class = 'MAGE'; w.historical_class = 'MAGE'

    # 第一次：明确候选寒冰箭 → 记录并展示
    w._hud_recommendation_report = lambda f, now: {
        'status': 'CANDIDATE', 'candidate': {'spellID': 116}, 'rows': []}
    w.sync_hud()
    assert seen[-1][0] == '寒冰箭'

    # 第二次：APL 暂时无候选 → 应沿用寒冰箭，而不是回退"职业图标"
    w._hud_recommendation_report = lambda f, now: {
        'status': 'NO_CANDIDATE', 'candidate': None, 'rows': []}
    w.sync_hud()
    assert seen[-1][0] == '寒冰箭'

    # 第三次：帧过期（fresh=False）→ 仍沿用寒冰箭
    w.latest_fields = {'观察帧时间': time.monotonic() - 5}
    w.sync_hud()
    assert seen[-1][0] == '寒冰箭'

    w.hud = real_hud
    w.close()


def test_hud_recommendation_falls_back_to_class_only_when_never_confirmed(app, tmp_path):
    """从未确认过任何候选时才回退职业图标。"""
    from qt_prototype.workbench import Workbench
    import time

    w = Workbench(tmp_path, observe=False)
    real_hud = w.hud
    seen = []

    class FakeHud:
        def set_recommendation(self, icon, name, attack=False):
            seen.append((name, attack))
        def set_details(self, **kw): pass
        def set_snapshot(self, *a): pass
        def set_control_state(self, *a, **k): pass
        def diagnostic_state(self): return {}
        def close(self): return True

    w.hud = FakeHud()
    w.observation_status = 'VALID'
    w.latest_fields = {'观察帧时间': time.monotonic()}
    w.current_class = 'MAGE'; w.historical_class = 'MAGE'
    w._hud_recommendation_report = lambda f, now: {
        'status': 'NO_CANDIDATE', 'candidate': None, 'rows': []}
    w.sync_hud()
    assert seen[-1][0] == '职业图标'
    w.hud = real_hud
    w.close()


def test_dispatch_glow_suppressed_out_of_combat(app, tmp_path, monkeypatch):
    """橙黄派发外框只在战斗中或 HUD 拉怪窗口出现；脱战暂停时不再沿用最后一帧脉冲。"""
    from qt_prototype.workbench import Workbench
    from hud_visual_state import COLORS
    import time

    w = Workbench(tmp_path, observe=False)
    w.observation_status = 'VALID'
    w.priority_active = True
    w.latest_fields = {'观察帧时间': time.monotonic(), '战斗': 0}
    w._hud_recommendation_report = lambda f, now: {
        'status': 'NO_CANDIDATE', 'candidate': None, 'rows': []}
    monkeypatch.setattr(w, '_hud_pull_window_open', lambda: False)
    # 即使脉冲状态仍为真，脱战暂停也不得绘制橙黄外框
    w.hud.dispatch_event({'event': 'priority_input_outcome', 'request_id': 'r-glow',
                          'input_outcome': 'INTERFACE_ACCEPTED_GAME_PENDING'})
    assert w.hud.visual.active
    w.sync_hud()
    assert w.hud.visual_style()['color'] is None
    assert w.hud.diagnostic_state()['派发外框允许'] is False

    # HUD 15 秒拉怪窗口：脱战也允许派发外框
    monkeypatch.setattr(w, '_hud_pull_window_open', lambda: True)
    w.sync_hud()
    assert w.hud.visual_style()['color'] == COLORS['ordinary']

    # 战斗中：正常允许
    monkeypatch.setattr(w, '_hud_pull_window_open', lambda: False)
    w.latest_fields = {'观察帧时间': time.monotonic(), '战斗': 1}
    w.sync_hud()
    assert w.hud.visual_style()['color'] == COLORS['ordinary']

    # 观察过期：不得沿用派发外框
    w.latest_fields = {'观察帧时间': time.monotonic() - 5, '战斗': 1}
    w.sync_hud()
    assert w.hud.visual_style()['color'] is None
    w.close()


def test_attacking_status_keeps_icon_bright_and_marquee_on(app):
    """'攻击中' 角标表示开关技能已公开确认开启：图标保持正常亮度，绿灯下跑马灯亮。"""
    h = ObservationHud()
    h.set_recommendation(_icon(), '自动攻击', attack=True)
    h.set_control_state('open', True, lamp='dispatch')
    h.set_recommendation_status('攻击中')
    assert h.recommendation_status == '攻击中'
    assert h.diagnostic_state()['推荐状态'] == '攻击中'
    assert h.marquee_active() is True
    # 非绿灯（待机/停止）仍不亮跑马灯；其余角标（如脱战暂停）也继续熄灭。
    h.set_control_state('open', True, lamp='standby')
    assert h.marquee_active() is False
    h.set_control_state('open', True, lamp='dispatch')
    h.set_recommendation_status('无候选')
    assert h.marquee_active() is False
    h.set_recommendation_status('攻击中')
    h.show(); app.processEvents()
    for mode in ObservationHud.SIZES:
        h.set_mode(mode)
        h._tick_marquee()
        h.update(); app.processEvents()
        assert h.recommendation_status == '攻击中'
    h.close()
