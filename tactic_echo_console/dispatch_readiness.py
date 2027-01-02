"""派发就绪与游戏门禁的领域判断（纯逻辑，无 Qt、无 I/O）。

从 workbench 抽出的第一段领域服务（ARCH-01）：输入是不可变快照，输出是
(bool, reason) / str。判断顺序与文案与原 workbench 方法逐字一致，
通过差分测试保证行为零差异。不改变任何门禁、资格或保护语义。
"""
from dataclasses import dataclass
from typing import Any, Optional

from condition_capabilities import MAINTENANCE_SUPPORTED_CLASSES
from maintenance_dispatch import configured_maintenance


@dataclass(frozen=True)
class ReadinessContext:
    """派发就绪判断所需的只读输入快照。

    所有字段都是判断时刻的取值副本；服务不写回 workbench，
    也不读取账本（journal_exists 由编排层按帧传入）。
    """
    maintenance_active: bool = False
    priority_active: bool = False
    error_locked: bool = False
    journal_exists: bool = False
    workspace_error: Any = None
    workspace_dirty: bool = False
    workspace_saved: Any = None
    workspace_data: Any = None
    selected: Optional[tuple] = None
    current_class: Optional[str] = None


def dispatch_start_readiness(ctx: ReadinessContext):
    """返回 (可启动, 原因)；判断顺序与文案与原 workbench._dispatch_start_readiness 完全一致。"""
    if ctx.maintenance_active: return True, '持续增益维护已手动启动'
    if ctx.priority_active: return True, '派发已启动'
    # 实验口径（全部豁免）：UNCONFIRMED 回执未决与输入异常锁定（error_locked）
    # 只作为独立留证/诊断记录，不再作为启动或继续派发的门禁。用户已明确要求
    # “永远不要因为输入回执这种事情暂停派发”。真实的暂停语义只保留用户主动
    # 停止/暂停、运行模式（stop/脱战）、职业与配置不匹配等正确性前提。
    # journal_exists 中仅部分发送/接口异常/调用阶段不明/记录损坏属输入异常保护，
    # 由 input_exception_protection 精确区分；UNCONFIRMED 前置仍全豁免，
    # 编排层 sync_dispatch_toggle 与 arm_* 同步为禁用态与一致文案。
    if ctx.workspace_error: return False, '工作区读取失败'
    if ctx.workspace_dirty: return False, '草稿未保存，请先保存工作区'
    if not isinstance(ctx.workspace_saved, dict): return False, '工作区尚未保存'
    if not ctx.selected: return False, '请先选择增益与紧急、APL 或列表循环方案'
    kind, class_ref, scene, rows = ctx.selected
    class_token = class_ref.split(':')[0] if isinstance(class_ref, str) else None
    if not ctx.current_class or ctx.current_class != class_token:
        return False, '实时职业未知或与所选方案不匹配'
    if kind == '增益与紧急':
        if class_token not in MAINTENANCE_SUPPORTED_CLASSES:
            return False, '增益维护方案职业未知，不可启动'
        current = (ctx.workspace_data.get('maintenance') or {}).get(class_token) if isinstance(ctx.workspace_data, dict) else None
        saved = (ctx.workspace_saved.get('maintenance') or {}).get(class_token)
        if current != saved: return False, '增益草稿与已保存配置不一致'
        if not isinstance(current, dict) or current.get('enabled') is not True:
            return False, '增益维护未启用'
        try: configured_maintenance(current)
        except (ValueError, TypeError) as exc: return False, str(exc)
        return True, '增益与紧急：持续维护可启动'
    if kind == '优先级推荐':
        saved = ((ctx.workspace_saved.get('apl') or {}).get('custom') or {}).get(class_token, {})
        if saved.get(scene) != rows: return False, 'APL 方案与已保存配置不一致'
        selected = ((ctx.workspace_saved.get('selectedPlans') or {}).get('apl', 'single'))
        enabled = ((ctx.workspace_saved.get('enabledPlans') or {}).get('apl') or {}).get(scene, scene == 'single')
    elif kind == '列表循环':
        saved = ((ctx.workspace_saved.get('classProfiles') or {}).get(class_ref) or {})
        if saved.get(scene) != rows: return False, '列表循环方案与已保存配置不一致'
        selected = ((ctx.workspace_saved.get('selectedPlans') or {}).get('manual', 'single'))
        enabled = ((ctx.workspace_saved.get('enabledPlans') or {}).get('manual') or {}).get(scene, scene == 'single')
    else:
        return False, '当前页面不是可派发方案'
    if not isinstance(rows, dict) or not rows:
        return False, '当前方案为空，请先添加并保存技能'
    if not any(isinstance(row, dict) and row.get('enabled', True) is True for row in rows.values()):
        return False, '当前方案没有启用的技能'
    if enabled is not True: return False, '当前方案已停用'
    if selected != scene: return False, '当前方案不是职业选用方案'
    return True, ('APL 优先级方案' if kind == '优先级推荐' else '列表循环方案') + '：可启动'


def dispatch_game_gate(control, fields, maintenance=False, outside_combat_allowed=False):
    """返回游戏门禁文案；只读 fields，不改写任何本地意图。

    control 为 fields['游戏派发控制']，由编排层提取后传入。
    maintenance=True 或 outside_combat_allowed=True（APL 高级「脱战可用」）表示
    公开战斗==0 时补增益／使用物品／脱战保护条目不依赖游戏端自动模式的 intent／gate
    状态，仍要求控制有效、许可与 AP 信号开启；战斗未知不推断为脱战，仍按常规意图与门禁复核。
    """
    if not isinstance(control, dict) or control.get('quality') != 'VALID':
        return '未知：等待有效游戏控制状态'
    if control.get('permission') is not True: return '阻断：游戏派发许可关闭'
    if control.get('signal') is not True: return '阻断：AP 信号关闭'
    # 2027-01-01 调整：脱战判定只认可公开战斗==0；未知（含 fields 缺失）不推断为脱战。
    out_of_combat_maintenance = (maintenance or outside_combat_allowed) and isinstance(fields, dict) and fields.get('战斗') == 0
    if not out_of_combat_maintenance:
        if control.get('intent') is not True: return '阻断：运行意图关闭'
    if control.get('mode') == 'stop': return '阻断：游戏处于停止模式'
    if control.get('mode') not in ('manual', 'auto', 'semi'): return '未知：游戏模式无效'
    if not out_of_combat_maintenance and control.get('gate') != 1:
        return '阻断：等待进入战斗' if control.get('gate') == 2 else '阻断：游戏门禁关闭'
    if control.get('mode') == 'semi' and not control.get('semi_key'): return '阻断：半自动触发键未配置'
    if (not (maintenance or outside_combat_allowed) and control.get('mode') == 'auto'
            and (not isinstance(fields, dict) or fields.get('战斗') != 1)):
        return '阻断：自动模式需要公开战斗状态'
    if out_of_combat_maintenance:
        return '已放行；增益维护脱战补增益／使用物品仍须魔兽前台、输入保护与动作身份复核'
    return '已放行；普通派发仅在采集对应的魔兽窗口为前台时发键'


# ---------------------------------------------------------------------------
# 本机运行模式（TEK QT 侧权威）
#
# 游戏端门禁常开后，intent/gate/mode 退化为静态许可，不再表达"什么时候跑"。
# 下面的纯函数只判断本机编排策略，不读游戏端控制区、不写任何状态。
# ---------------------------------------------------------------------------
def input_exception_protection(snapshot):
    """区分输入异常保护与 UNCONFIRMED 豁免：只阻断部分发送/接口异常/阶段不明/记录损坏。

    `INTERFACE_ACCEPTED_GAME_PENDING` 表示接口已接受、游戏回执未知，按用户决定不阻断。
    """
    if not isinstance(snapshot, dict):
        return False
    state = snapshot.get('state')
    if state in ('UNREADABLE', 'INPUT_CALLING'):
        return True
    if state == 'INPUT_UNKNOWN':
        return snapshot.get('input_outcome') != 'INTERFACE_ACCEPTED_GAME_PENDING'
    return False


DISPATCH_MODES = ('auto', 'semi', 'manual', 'stop')
MODE_LABELS = {'auto': '自动启停', 'semi': '半自动', 'manual': '手动', 'stop': '停止'}

# S1 宽限窗（2027-01-02 用户确认 300ms）：本机 auto 模式下战斗状态未知时，
# 先沿用上一次明确的战斗值；连续未知超过该窗口才暂停。只改“何时喊停”的节奏，
# 不改发键资格——choose() 仍要求战斗字段明确，宽限内不会发出任何按键。
AUTO_COMBAT_UNKNOWN_GRACE = 0.3


def dispatch_mode_gate(mode, semi_key=None):
    """返回 (本机模式是否放行, 说明)。只判断模式本身的可用性。"""
    if mode not in DISPATCH_MODES:
        return False, '未知：本机运行模式无效'
    if mode == 'stop':
        return False, '停止模式：不发起派发'
    if mode == 'semi' and not isinstance(semi_key, str):
        return False, '半自动模式：请先设置实体触发键'
    return True, MODE_LABELS.get(mode, mode) + '：本机模式放行'


def dispatch_mode_auto_action(mode, combat, active, ready, paused, maintenance=False, outside_combat_allowed=False):
    """自动模式的每帧动作：返回 (start / pause / none, 说明)。

    paused 表示本场战斗中用户手动暂停过；脱战即清除，下一场战斗重新自动启动。
    maintenance=True 或 outside_combat_allowed=True（APL 高级「脱战可用」）表示
    公开战斗==0 时不暂停、可启动；战斗未知不推断为脱战，按常规脱战暂停／等待处理。
    combat=None 表示战斗状态未知（含宽限窗超时），与明确脱战（combat==0）分开给文案。
    """
    if mode != 'auto':
        return 'none', ''
    if combat != 1:
        # 2027-01-01 调整：脱战分支只认可战斗明确为 0；未知保持常规处理。
        if (maintenance or outside_combat_allowed) and combat == 0:
            if active:
                return 'none', '自动模式：增益维护脱战继续'
            if paused:
                return 'none', '自动模式：本场战斗已手动暂停'
            if not ready:
                return 'none', '自动模式：本地就绪不足'
            return 'start', '自动模式：脱战且本地就绪，开始增益维护'
        if combat == 0:
            return ('pause', '自动模式：脱战暂停') if active else ('none', '自动模式：等待进入战斗')
        # S1：未知（宽限窗超时后）不冒充脱战，单独说明等待的是观察恢复。
        return ('pause', '自动模式：战斗状态未知暂停') if active else ('none', '自动模式：战斗状态未知，等待恢复')
    if paused:
        return 'none', '自动模式：本场战斗已手动暂停'
    if active:
        return 'none', '自动模式：运行中'
    if not ready:
        return 'none', '自动模式：本地就绪不足'
    return 'start', '自动模式：进战斗且本地就绪'
