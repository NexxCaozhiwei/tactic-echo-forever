"""输入接口调用结果分类；游戏动作结果只由公开回执确认。"""

INPUT_NOT_CALLED = 'NOT_CALLED'
INPUT_CALLING = 'INPUT_CALLING'
INPUT_ACCEPTED_GAME_PENDING = 'INTERFACE_ACCEPTED_GAME_PENDING'
INPUT_PARTIAL_UNKNOWN = 'INTERFACE_PARTIAL_RESULT_UNKNOWN'
INPUT_EXCEPTION_UNKNOWN = 'INTERFACE_EXCEPTION_RESULT_UNKNOWN'
INPUT_REJECTED_BEFORE_NATIVE_CALL = 'INTERFACE_REJECTED_BEFORE_NATIVE_CALL'
INPUT_REPORTED_FAILURE_UNKNOWN = 'INTERFACE_REPORTED_FAILURE_RESULT_UNKNOWN'

INPUT_OUTCOMES = frozenset({
    INPUT_ACCEPTED_GAME_PENDING,
    INPUT_PARTIAL_UNKNOWN,
    INPUT_EXCEPTION_UNKNOWN,
    INPUT_REJECTED_BEFORE_NATIVE_CALL,
    INPUT_REPORTED_FAILURE_UNKNOWN,
})


def classify_dispatch_result(result=None, error=None):
    """分类输入接口结果，不把接口接受误认为游戏动作成功。"""
    if error is not None:
        return INPUT_EXCEPTION_UNKNOWN, f'{type(error).__name__}: {error}'
    if result is None:
        return INPUT_REPORTED_FAILURE_UNKNOWN, 'dispatch_missing_result'

    reason = str(getattr(result, 'reason', '') or 'dispatch_not_sent')
    if getattr(result, 'sent', None) is True:
        return INPUT_ACCEPTED_GAME_PENDING, reason
    if reason.startswith('sendinput_partial:'):
        return INPUT_PARTIAL_UNKNOWN, reason
    if reason.startswith('sendinput_exception:'):
        return INPUT_EXCEPTION_UNKNOWN, reason
    if reason.startswith(('unsupported_key:', 'invalid_binding:', 'binding_', 'binding_plan_invalid:')):
        return INPUT_REJECTED_BEFORE_NATIVE_CALL, reason
    return INPUT_REPORTED_FAILURE_UNKNOWN, reason
