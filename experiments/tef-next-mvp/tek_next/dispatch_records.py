"""派发审计与持久回执的共享写入边界。"""


def _write(audit, event, fields):
    try:
        return audit is not None and audit.write(event, **fields) is True
    except Exception:
        return False


def persist_before_input_call(journal, audit, request_id, event, **fields):
    """先封存“可能进入输入调用”，再写审计；任一失败都不放行输入。"""
    try:
        if journal is None or journal.mark_input_calling(request_id) is not True:
            return False
    except Exception:
        return False
    return _write(audit, event, fields)


def persist_input_outcome(journal, audit, request_id, event, outcome, reason, **fields):
    """持久保存接口结果，同时记录审计；任一失败都保留待核查锁。"""
    journal_ok = False
    try:
        journal_ok = journal is not None and journal.mark_input_outcome(
            request_id, outcome, reason
        ) is True
    except Exception:
        journal_ok = False
    audit_ok = _write(audit, event, {
        **fields,
        'request_id': request_id,
        'input_outcome': outcome,
        'input_reason': str(reason)[:500],
        'game_result': 'WAITING_PUBLIC_RECEIPT',
    })
    return journal_ok and audit_ok


def persist_receipt_state(audit, event, **fields):
    """写入回执状态变化；写入失败时调用方必须保留运行锁。"""
    return _write(audit, event, fields)


def persist_receipt_resolution(journal, audit, request_id, status, receipt,
                               event, **fields):
    """先写终态审计，再结清持久尝试，最后才允许调用方推进策略。"""
    if not _write(audit, event, {
        **fields,
        'request_id': request_id,
        'outcome': status,
        'receipt': receipt,
    }):
        return False
    try:
        if journal is None:return False
        if journal.resolve(request_id, status, receipt) is True:return True
        # 若记录已被实验口径提前转存为独立留证，公开回执仍应自动结清，
        # 不应把已经能从日志判定的事实再抛给人工核查。
        backfill=getattr(journal,'resolve_deferred',None)
        return callable(backfill) and backfill(request_id, status, receipt) is True
    except Exception:
        return False


def settle_not_called_attempt(run, journal, request_id, reason):
    """仅凭当前调用栈确认输入器未调用时，结清 PREPARED/CALLING 记录。"""
    if not getattr(run, 'attempted', False):
        return True
    if getattr(run, 'external_call_started', False):
        return False
    try:
        state_reader = getattr(journal, 'state', None)
        state = state_reader() if callable(state_reader) else None
    except Exception:
        return False
    if state == 'CLEAR':
        return True
    if state in ('PREPARED', 'INPUT_CALLING'):
        resolver = getattr(journal, 'resolve_not_called', None)
        if not callable(resolver):
            return False
        try:
            return resolver(request_id, reason) is True
        except Exception:
            return False
    # 不可读、身份不符或已有接口结果的记录不得按“未调用”清除。
    return False
