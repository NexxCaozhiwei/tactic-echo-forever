"""新版执行器使用的有界触发额度状态。"""


def selection_identity(generation):
    """把公开目标选择代次规范化为选择周期身份；不推断目标实体 GUID。

    Format 10 的「目标代次」是 PLAYER_TARGET_CHANGED 的公开计数，与原版
    `SELECTION:<usageTargetSerial>` 回退层等价；它只标记一次目标选择周期，
    不能证明两个时刻是同一个目标实体，也不在周期内升级为 GUID 身份。
    """
    if type(generation) is int and 0 <= generation <= 0xFFFFFFFF:
        return 'SELECTION:%d' % generation
    return None


def _normalize_target(target):
    if isinstance(target, str) and target.startswith('SELECTION:'):
        suffix = target[len('SELECTION:'):]
        if suffix.isdigit():
            return selection_identity(int(suffix))
        return None
    return selection_identity(target)


class TriggerPolicyState:
    """公开条件重触发、每目标选择周期与每战斗触发；未知状态不重置额度。"""

    MAX_ENTRIES = 256
    MAX_TARGETS = 256

    def __init__(self):
        self.consumed = set()
        self.combat_consumed = {}
        self.target_consumed = {}
        self.combat_epoch = 0
        self.last_combat = None
        self.combat_rebaseline = False

    def _total_entries(self):
        return (len(self.consumed) + len(self.combat_consumed)
                + sum(len(keys) for keys in self.target_consumed.values()))

    def invalidate_combat_context(self):
        """丢弃断线前的战斗边界；保留已消费记录，等待新鲜脱战基线。"""
        self.last_combat = None
        self.combat_rebaseline = True

    def observe_combat(self, combat):
        if type(combat) is not bool:
            return
        if self.combat_rebaseline:
            if combat is False:
                self.combat_epoch += 1
                if self.combat_epoch < 1:
                    self.combat_epoch = 1
                self.last_combat = False
                self.combat_rebaseline = False
            # 断线后的首个 TRUE 不能证明与旧战斗的边界；保持 UNKNOWN。
            return
        if self.last_combat is True and combat is False:
            self.combat_epoch += 1
        elif combat is True and self.combat_epoch == 0:
            self.combat_epoch = 1
        self.last_combat = combat

    def check(self, key, trigger, strategy_result, *, observe=False, combat=None, target=None):
        if trigger == "continuous":
            return True, ""
        if trigger == "target":
            identity = _normalize_target(target)
            if identity is None:
                return None, "目标选择周期未知；每目标额度保持阻断"
            if strategy_result is None:
                return None, "触发策略条件未知；保持当前额度状态"
            if strategy_result is False:
                return False, "触发策略条件未满足"
            consumed = self.target_consumed.get(identity, set())
            if key in consumed:
                return False, "本目标选择周期已由精确成功回执消耗"
            if key not in self.consumed and key not in self.combat_consumed and self._total_entries() >= self.MAX_ENTRIES:
                return None, "触发额度记录达到容量上限"
            if identity not in self.target_consumed and len(self.target_consumed) >= self.MAX_TARGETS:
                return None, "每目标选择周期记录达到容量上限"
            return True, "本目标选择周期可用（公开选择周期身份，非目标实体 GUID）"
        if trigger == "combat":
            self.observe_combat(combat)
            if self.combat_rebaseline:
                return None, "观察会话变化；等待公开脱战基线后确认每战斗额度"
            if strategy_result is None:
                return None, "触发策略条件未知；保持当前额度状态"
            if strategy_result is False:
                return False, "触发策略条件未满足"
            if type(combat) is not bool:
                return None, "公开战斗状态未知；无法确定每战斗触发额度"
            if combat is False:
                return False, "每战斗触发：等待进入战斗"
            if self.combat_consumed.get(key) == self.combat_epoch:
                return False, "本战斗触发已由精确成功回执消耗"
            if key not in self.combat_consumed and key not in self.consumed and self._total_entries() >= self.MAX_ENTRIES:
                return None, "触发额度记录达到容量上限"
            return True, "本战斗触发可用"
        if trigger != "edge":
            return None, "该触发方式尚未接入执行"
        if observe and strategy_result is False:
            self.consumed.discard(key)
        if strategy_result is None:
            return None, "触发策略条件未知；保持当前额度状态"
        if strategy_result is False:
            return False, "触发策略条件未满足"
        if key in self.consumed:
            return False, "本次条件触发已由精确成功回执消耗"
        if key not in self.combat_consumed and self._total_entries() >= self.MAX_ENTRIES:
            return None, "触发额度记录达到容量上限"
        return True, "条件触发可用"

    def succeeded(self, key, trigger, *, epoch=None, target=None):
        if trigger == "continuous":
            return True
        if trigger == "target":
            identity = _normalize_target(target)
            if identity is None:
                return False
            consumed = self.target_consumed.get(identity, set())
            if (key not in consumed and key not in self.consumed
                    and key not in self.combat_consumed and self._total_entries() >= self.MAX_ENTRIES):
                return False
            if identity not in self.target_consumed and len(self.target_consumed) >= self.MAX_TARGETS:
                return False
            self.target_consumed.setdefault(identity, set()).add(key)
            return True
        if trigger == "combat":
            if type(epoch) is not int or epoch < 1:
                return False
            if key not in self.combat_consumed and key not in self.consumed and self._total_entries() >= self.MAX_ENTRIES:
                return False
            self.combat_consumed[key] = epoch
            return True
        if trigger != "edge":
            return False
        if key not in self.consumed and key not in self.combat_consumed and self._total_entries() >= self.MAX_ENTRIES:
            return False
        self.consumed.add(key)
        return True

    def observe_false(self, key, strategy_result):
        if strategy_result is False:
            self.consumed.discard(key)
