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
    if ctx.error_locked: return False, '输入异常达到保护阈值；请核查日志并手动恢复'
    pending = ctx.journal_exists
    if pending: return False, '存在输入结果待人工核查；核查前禁止启动或继续'
    if ctx.workspace_error: return False, '工作区读取失败'
    if ctx.workspace_dirty: return False, '草稿未保存，请先保存工作区'
    if not isinstance(ctx.workspace_saved, dict): return False, '工作区尚未保存'
    if not ctx.selected: return False, '请先选择增益与紧急、APL 或列表循环方案'
    kind, class_ref, scene, rows = ctx.selected
    if kind != '优先级推荐' and pending:
        return False, '存在待核查的输入尝试；检查游戏和审计日志后，使用界面顶部的“核查并解除旧锁定”'
    class_token = class_ref.split(':')[0] if isinstance(class_ref, str) else None
    if not ctx.current_class or ctx.current_class != class_token:
        return False, '实时职业未知或与所选方案不匹配'
    if kind == '增益与紧急':
        if class_token not in MAINTENANCE_SUPPORTED_CLASSES:
            return False, '增益维护当前仅支持法师；其他职业配置只保留，不可启动'
        current = (ctx.workspace_data.get('maintenance') or {}).get('MAGE') if isinstance(ctx.workspace_data, dict) else None
        saved = (ctx.workspace_saved.get('maintenance') or {}).get('MAGE')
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


def dispatch_game_gate(control, fields):
    """返回游戏门禁文案；只读 fields，不改写任何本地意图。

    control 为 fields['游戏派发控制']，由编排层提取后传入。
    """
    if not isinstance(control, dict) or control.get('quality') != 'VALID':
        return '未知：等待有效游戏控制状态'
    if control.get('permission') is not True: return '阻断：游戏派发许可关闭'
    if control.get('signal') is not True: return '阻断：AP 信号关闭'
    if control.get('intent') is not True: return '阻断：运行意图关闭'
    if control.get('mode') == 'stop': return '阻断：游戏处于停止模式'
    if control.get('mode') not in ('manual', 'auto', 'semi'): return '未知：游戏模式无效'
    if control.get('gate') != 1:
        return '阻断：等待进入战斗' if control.get('gate') == 2 else '阻断：游戏门禁关闭'
    if control.get('mode') == 'semi' and not control.get('semi_key'): return '阻断：半自动触发键未配置'
    if control.get('mode') == 'auto' and (not isinstance(fields, dict) or fields.get('战斗') != 1):
        return '阻断：自动模式需要公开战斗状态'
    return '已放行；普通派发仅在采集对应的魔兽窗口为前台时发键'
