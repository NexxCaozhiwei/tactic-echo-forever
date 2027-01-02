"""TEFN 门禁常开旁路 + TEK QT 接管运行模式的迁移回归。

覆盖三层：
1. 本机模式纯逻辑（dispatch_readiness）
2. 游戏端实验探针 RuntimeControls.lua 的常开旁路静态契约 + Format10 帧解析
3. Qt 工作台模式下拉框位置与启停语义
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from dispatch_readiness import (DISPATCH_MODES, dispatch_mode_gate,
                                dispatch_mode_auto_action)
from format10_observer import runtime_controls


# ---------------------------------------------------------------------------
# 1. 纯逻辑
# ---------------------------------------------------------------------------

def test_dispatch_modes_are_exactly_the_four_declared():
    assert DISPATCH_MODES == ('auto', 'semi', 'manual', 'stop')


@pytest.mark.parametrize('mode,key,ok,reason_part', [
    ('manual', None, True, '手动'),
    ('auto', None, True, '自动启停'),
    ('semi', None, False, '触发键'),
    ('semi', 'F1', True, '半自动'),
    ('stop', 'F1', False, '停止模式'),
    ('bogus', None, False, '无效'),
])
def test_dispatch_mode_gate(mode, key, ok, reason_part):
    allowed, reason = dispatch_mode_gate(mode, key)
    assert allowed is ok
    assert reason_part in reason


@pytest.mark.parametrize('combat,active,ready,paused,action', [
    (1, False, True, False, 'start'),
    (1, False, False, False, 'none'),
    (1, False, True, True, 'none'),
    (1, True, True, False, 'none'),
    (0, True, True, False, 'pause'),
    (0, False, True, False, 'none'),
])
def test_auto_mode_per_frame_action(combat, active, ready, paused, action):
    got, _ = dispatch_mode_auto_action('auto', combat, active, ready, paused)
    assert got == action


def test_non_auto_modes_never_drive_auto_start():
    for mode in ('manual', 'semi', 'stop'):
        assert dispatch_mode_auto_action(mode, 1, False, True, False)[0] == 'none'


@pytest.mark.parametrize('combat,active,ready,paused,action', [
    (0, True, True, False, 'none'),
    (0, False, True, False, 'start'),
    (0, False, False, False, 'none'),
    (0, False, True, True, 'none'),
    (1, True, True, False, 'none'),
    (1, False, True, False, 'start'),
    # 2027-01-01 调整：战斗未知不推断为脱战，增益维护按常规暂停／等待处理。
    (None, True, True, False, 'pause'),
    (None, False, True, False, 'none'),
])
def test_auto_mode_maintenance_continues_and_starts_out_of_combat(combat, active, ready, paused, action):
    got, _ = dispatch_mode_auto_action('auto', combat, active, ready, paused, maintenance=True)
    assert got == action


# ---------------------------------------------------------------------------
# 2. 游戏端实验探针：门禁常开旁路
# ---------------------------------------------------------------------------

LUA = Path(r"E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe\RuntimeControls.lua")


def test_game_probe_gate_is_bypassed_in_source():
    if not LUA.exists():
        pytest.skip('游戏端实验探针未部署')
    source = LUA.read_text(encoding='utf-8')
    assert 'local GATE_BYPASS=true' in source
    # 初始化即常开
    assert 'M.state.intent=true; M.state.gate=1' in source
    # HUD 开关不再改写实际许可
    assert 'key=="mode") then' in source
    # 战斗联动整段跳过
    assert 'if GATE_BYPASS then return end' in source
    # 帧输出强制放行，同时保留半自动键编码
    assert 'payload[67]=1; payload[68]=1; payload[69]=modes.manual; payload[70]=0' in source
    assert 'payload[71]=1; payload[72]=1; payload[73]=s.revision' in source
    assert 'payload[74]=M.semiKeyReady' in source


def test_game_probe_lua_still_parses():
    if not LUA.exists():
        pytest.skip('游戏端实验探针未部署')
    import lupa.lua51 as lua
    source = LUA.read_text(encoding='utf-8')
    assert callable(lua.LuaRuntime().compile(source))


def test_format10_frame_of_bypassed_game_gate_is_valid_and_open():
    payload = [0] * 74
    payload[64] = 235
    payload[65] = 2
    payload[66] = 1      # permission
    payload[67] = 1      # signal
    payload[68] = 2      # manual
    payload[69] = 0      # autoStart
    payload[70] = 1      # intent
    payload[71] = 1      # gate
    payload[72] = 7      # revision
    payload[73] = 0      # semi key
    control = runtime_controls(payload)
    assert control['quality'] == 'VALID'
    assert control['permission'] is True and control['signal'] is True
    assert control['intent'] is True and control['gate'] == 1
    assert control['mode'] == 'manual'
    assert control['semi_key'] is None

    payload[73] = 37      # 游戏端 semiKeys.F1=37，QT 仍可读到作为半自动键默认值
    assert runtime_controls(payload)['semi_key'] == 'F1'


# ---------------------------------------------------------------------------
# 3. Qt 工作台：模式选择位于派发按钮之后
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _ready_workbench(app, tmp_path):
    import copy
    from qt_prototype.workbench import Workbench
    w = Workbench(tmp_path, observe=False)
    rows = {1: {'spellID': 10157, 'enabled': True}}
    saved = {'apl': {'custom': {'MAGE': {'single': rows}}},
             'selectedPlans': {'apl': 'single'},
             'enabledPlans': {'apl': {'single': True}}}
    w.workspace.data = copy.deepcopy(saved)
    w.workspace.saved = copy.deepcopy(saved)
    w.current_class = 'MAGE'
    w.selected = ('优先级推荐', 'MAGE:base', 'single', rows)
    w.sync_dispatch_toggle()
    return w


def test_mode_combo_sits_right_after_dispatch_toggle(app, tmp_path):
    w = _ready_workbench(app, tmp_path)
    top = w.dispatch_toggle.parent().layout().itemAt(0).layout()
    assert top.indexOf(w.dispatch_mode_combo) == top.indexOf(w.dispatch_toggle) + 1
    assert w.dispatch_mode_combo.currentData() == 'auto'
    assert [w.dispatch_mode_combo.itemData(i) for i in range(w.dispatch_mode_combo.count())] == list(DISPATCH_MODES)
    w.close()


def test_stop_mode_disables_dispatch_button(app, tmp_path):
    w = _ready_workbench(app, tmp_path)
    assert w.dispatch_toggle.isEnabled()
    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('stop'))
    assert w.dispatch_mode == 'stop'
    assert not w.dispatch_toggle.isEnabled()
    assert '停止模式' in w.dispatch_toggle.text()
    assert '停止' in w.dispatch_state.text()
    w.close()


def test_semi_mode_requires_explicit_trigger_key(app, tmp_path):
    w = _ready_workbench(app, tmp_path)
    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('semi'))
    assert w.dispatch_mode == 'semi'
    assert w.semi_key_combo.isEnabled()
    assert not w.dispatch_toggle.isEnabled()
    assert '触发键' in w.dispatch_toggle.text()

    w.semi_key_combo.setCurrentIndex(w.semi_key_combo.findData('F1'))
    assert w.dispatch_semi_key == 'F1'
    assert w.dispatch_toggle.isEnabled()
    # 切回手动模式后触发键不再作为放行条件
    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('manual'))
    assert not w.semi_key_combo.isEnabled()
    assert w.dispatch_toggle.isEnabled()
    w.close()


def test_auto_mode_starts_on_combat_entering_and_pauses_on_leaving(app, tmp_path):
    w = _ready_workbench(app, tmp_path)
    w._dispatch_start_readiness = lambda pending=None: (True, 'ok')
    calls = []
    w.arm_priority_once = lambda: (calls.append('start'), setattr(w, 'priority_active', True))
    w.pause_priority = lambda reason='手动暂停', **kwargs: (calls.append(('pause', reason)), setattr(w, 'priority_active', False))

    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('auto'))
    w._drive_auto_mode({'战斗': 1}, False)   # 第一次仅记录战斗状态
    assert calls == []
    w._drive_auto_mode({'战斗': 1}, False)   # 同场战斗持续，满足就绪即启动
    assert calls == ['start']

    w._drive_auto_mode({'战斗': 0}, False)   # 脱战暂停，保留进度
    assert calls[-1][0] == 'pause'
    assert '脱战' in calls[-1][1]
    assert not w.priority_active
    w.close()


def test_manual_pause_blocks_restart_until_next_combat(app, tmp_path):
    w = _ready_workbench(app, tmp_path)
    w._dispatch_start_readiness = lambda pending=None: (True, 'ok')
    calls = []
    w.arm_priority_once = lambda: (calls.append('start'), setattr(w, 'priority_active', True))
    w.pause_priority = lambda reason='手动暂停', **kwargs: (calls.append(('pause', reason)), setattr(w, 'priority_active', False))

    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('auto'))
    w._drive_auto_mode({'战斗': 1}, False)
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls == ['start']
    w.auto_paused = True
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls == ['start']
    w._drive_auto_mode({'战斗': 0}, False)   # 脱战清掉本场暂停标记
    w._drive_auto_mode({'战斗': 1}, False)
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls[-1] == 'start'
    w.close()


def test_auto_mode_unknown_combat_grace_window(app, tmp_path):
    """S1（2027-01-02 用户确认 300ms）：战斗单帧未知沿用上次明确值不立即暂停。

    连续未知超过宽限窗才按未知暂停（不冒充脱战）；发键资格链路不变。
    """
    import time as _time
    w = _ready_workbench(app, tmp_path)
    w._dispatch_start_readiness = lambda pending=None: (True, 'ok')
    calls = []
    w.arm_priority_once = lambda: (calls.append('start'), setattr(w, 'priority_active', True))
    w.pause_priority = lambda reason='手动暂停', **kwargs: (calls.append(('pause', reason)), setattr(w, 'priority_active', False))

    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('auto'))
    w._drive_auto_mode({'战斗': 1}, False)
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls == ['start']
    # 单帧未知：宽限窗内沿用“战斗中”，运行中不暂停也不重启。
    w._drive_auto_mode({}, False)
    assert calls == ['start'] and w.priority_active is True
    # 恢复明确战斗：继续运行，全程无暂停记录。
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls == ['start']
    # 连续未知超过 300ms：按战斗状态未知暂停，文案不冒充脱战。
    w.auto_combat_unknown_since = _time.monotonic() - 0.4
    w._drive_auto_mode({}, False)
    assert calls[-1][0] == 'pause'
    assert '战斗状态未知' in calls[-1][1]
    assert '脱战' not in calls[-1][1]
    # 战斗恢复明确 1：清除暂停标记并重新自动启动。
    w._drive_auto_mode({'战斗': 1}, False)
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls[-1] == 'start'
    w.close()


def test_hud_run_state_and_issue_distinguish_standby_from_hard_stop(app, tmp_path):
    """S4：硬停止与关门待机在运行状态与原因行中分开文案，说明如何恢复。"""
    w = _ready_workbench(app, tmp_path)
    # 关门待机：待命文案 + 待机原因
    w.hud_run_intent = True; w.hud_gate_standby = True; w.hud_intent_stopped = False
    assert w._hud_run_state({'state': 'CLEAR'}) == '待命 · 进战自动派发'
    issue = w._hud_current_issue({}, True, {'state': 'CLEAR'})
    assert '关门待机' in issue and '下一场战斗' in issue
    # 硬停止：停止文案 + Ctrl+左键恢复提示
    w.hud_intent_stopped = True
    assert w._hud_run_state({'state': 'CLEAR'}) == '已硬停止 · Ctrl+左键恢复'
    issue = w._hud_current_issue({}, True, {'state': 'CLEAR'})
    assert 'Ctrl+左键' in issue
    w.close()


def test_hud_issue_flags_gate_stall_while_in_combat(app, tmp_path):
    """S2 桌面侧提示：公开战斗==1 且游戏端门禁仍等待时，原因行指出门禁未跟进。"""
    w = _ready_workbench(app, tmp_path)
    w.priority_active = True
    fields = {'战斗': 1, '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
              'intent': True, 'gate': 2, 'mode': 'manual', 'revision': 3, 'semi_key': None}}
    w.latest_fields = fields
    issue = w._hud_current_issue(fields, True, {'state': 'CLEAR'})
    assert '阻断：等待进入战斗' in issue and '门禁未跟进' in issue
    w.close()


def test_dispatch_gate_stall_reported_once_per_episode(app, tmp_path):
    """S5：战斗中门禁停滞超过 2 秒只向问题库上报一次 WARNING 副本；解除即复位。"""
    import time as _time
    w = _ready_workbench(app, tmp_path)
    stall_issue = '阻断：等待进入战斗（公开战斗已确认；游戏端门禁未跟进，检查游戏端插件更新状态）'
    fields = {'战斗': 1}
    w._observe_dispatch_stall(stall_issue, fields, True)      # 首帧：只记录起点
    assert w.issue_collector.counts()[0] == 0
    w._observe_dispatch_stall(stall_issue, fields, True)      # 宽限内：不上报
    assert w.issue_collector.counts()[0] == 0
    w.gate_stall_since = _time.monotonic() - 2.5              # 超过 2 秒：上报一次
    w._observe_dispatch_stall(stall_issue, fields, True)
    assert w.issue_collector.counts()[0] == 1
    w._observe_dispatch_stall(stall_issue, fields, True)      # 已上报：不重复
    assert w.issue_collector.counts()[0] == 1
    w._observe_dispatch_stall('无', {'战斗': 0}, True)        # 停滞解除：复位
    assert w.gate_stall_since is None and w.gate_stall_reported is False
    w.close()


def test_startup_sync_runs_in_background_after_window(app, tmp_path):
    """2027-01-02 用户确认：启动远端同步改为窗口显示后的后台任务，不挡窗口。

    设置关闭时完全不启动任务；发现更新时写重启信标并 request_exit。
    """
    import qt_prototype.workbench as wb
    from qt_prototype.app_settings import AppSettingsStore
    w = _ready_workbench(app, tmp_path)
    # 默认设置开启：启动同步以 startup_sync 为动作、startup 回调为 on_success。
    calls = {}
    w._start_remote_task = lambda action, *args, on_success=None, on_error=None, **kwargs: (
        calls.update(action=action, args=args, on_success=on_success))
    w._run_startup_sync()
    assert calls['action'] is wb.startup_sync
    assert calls['on_success'].__name__ == '_handle_startup_update_result'
    # restart 结果：写重启信标并 request_exit，不弹任何对话框。
    exits = []
    w.request_exit = lambda: exits.append(True)
    w._handle_startup_update_result({'restart': True, 'message': '已同步远端更新',
                                     'from_commit': 'aa', 'to_commit': 'bb'})
    from auto_update import read_restart_request
    assert read_restart_request(tmp_path)['to_commit'] == 'bb'
    assert exits == [True]
    # 设置关闭：完全不启动后台任务。
    settings = AppSettingsStore(tmp_path / 'app-settings.json').load()
    settings['auto_update_enabled'] = False
    AppSettingsStore(tmp_path / 'app-settings.json').save(settings)
    calls.clear()
    w._run_startup_sync()
    assert 'action' not in calls
    w.close()


def test_hud_standby_cleared_on_next_combat_after_single_shot(app, tmp_path):
    """HUD 单发关门待机不得跨战斗轮次永久锁死自动派发。

    同场战斗中保持待机（用户显式意图）；脱战再进战是全新战斗轮次，
    自动模式应能重新开门，否则预派发/接续会一直停住。
    """
    w = _ready_workbench(app, tmp_path)
    w._dispatch_start_readiness = lambda pending=None: (True, 'ok')
    calls = []
    w.arm_priority_once = lambda: (calls.append('start'), setattr(w, 'priority_active', True))
    w.pause_priority = lambda reason='手动暂停', **kwargs: (calls.append(('pause', reason)), setattr(w, 'priority_active', False))

    w.dispatch_mode_combo.setCurrentIndex(w.dispatch_mode_combo.findData('auto'))
    w._drive_auto_mode({'战斗': 1}, False)   # 进战，auto_last_combat=1
    w.hud_gate_standby = True                # HUD 单发关门待机
    w.hud_single_shot = True
    w.auto_paused = True
    w._drive_auto_mode({'战斗': 1}, False)   # 同场战斗：保持待机，不重新开门
    assert 'start' not in calls and w.hud_gate_standby is True

    w._drive_auto_mode({'战斗': 0}, False)   # 脱战：清除待机与暂停
    assert w.hud_gate_standby is False and w.hud_single_shot is False
    assert w.auto_paused is False

    w._drive_auto_mode({'战斗': 1}, False)   # 下一场战斗：重新自动开门
    w._drive_auto_mode({'战斗': 1}, False)
    assert calls[-1] == 'start' and w.priority_active is True
    w.close()
