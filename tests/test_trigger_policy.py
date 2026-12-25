import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tactic_echo_console"))
from trigger_policy import TriggerPolicyState


def test_combat_trigger_requires_known_combat_and_consumes_one_epoch():
    policy = TriggerPolicyState()
    waiting, reason = policy.check(("row", 1), "combat", True, combat=False)
    assert waiting is False and "等待进入战斗" in reason
    policy.observe_combat(True)
    allowed, reason = policy.check(("row", 1), "combat", True, combat=True)
    assert allowed is True and policy.combat_epoch == 1
    assert policy.succeeded(("row", 1), "combat", epoch=policy.combat_epoch)
    spent, reason = policy.check(("row", 1), "combat", True, combat=True)
    assert spent is False and "精确成功回执消耗" in reason


def test_unknown_combat_does_not_start_or_reset_an_epoch():
    policy = TriggerPolicyState()
    policy.observe_combat(True)
    assert policy.combat_epoch == 1
    unknown, reason = policy.check(("row", 1), "combat", True, combat=None)
    assert unknown is None and "战斗状态未知" in reason
    assert policy.combat_epoch == 1 and policy.last_combat is True


def test_success_from_previous_combat_does_not_consume_the_next_combat():
    policy = TriggerPolicyState()
    policy.observe_combat(True)
    previous_epoch = policy.combat_epoch
    policy.observe_combat(False)
    policy.observe_combat(True)
    assert policy.combat_epoch == previous_epoch + 1
    assert policy.succeeded(("row", 1), "combat", epoch=previous_epoch)
    allowed, _ = policy.check(("row", 1), "combat", True, combat=True)
    assert allowed is True


def test_trigger_storage_has_a_strict_total_capacity():
    policy = TriggerPolicyState()
    for index in range(policy.MAX_ENTRIES):
        assert policy.succeeded(("row", index), "edge")
    allowed, reason = policy.check(("row", 999), "edge", True)
    assert allowed is None and "容量上限" in reason
    assert not policy.succeeded(("row", 1000), "edge")
