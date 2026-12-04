"""独立观察槽位的实验编码；本模块尚未接入实时采集或派发。"""

SLOTS_PER_KIND = 16
SLOT_BYTES = 15
KIND_AURA = 1
KIND_CDM = 2
UNKNOWN = 0
PUBLIC_ACTIVE = 1
PUBLIC_INACTIVE = 2
NATIVE_ACTIVE = 3
NATIVE_INACTIVE = 4


def _uint(value, maximum, name):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(name + ' 无效')
    return value


def _triple(value):
    return [(value >> 16) & 255, (value >> 8) & 255, value & 255]


def _checksum(payload, session, tick, revision, index):
    a = b = 0
    for value in [*payload, session, tick, revision >> 8, revision & 255, index]:
        a = (a + value) % 256
        b = (b + a) % 255
    return a, b


def encode_slot(row, session, tick, revision, index):
    """绑定槽号、会话、心跳及配置代次；未知值不能视为不活动。"""
    _uint(session, 255, '会话'); _uint(tick, 255, '心跳')
    _uint(revision, 65535, '代次'); _uint(index, 31, '槽号')
    if not isinstance(row, dict): raise ValueError('槽位无效')
    kind = _uint(row.get('kind'), 2, '类别')
    expected = KIND_AURA if index < SLOTS_PER_KIND else KIND_CDM
    if kind not in (0, expected): raise ValueError('槽位类别不匹配')
    enabled = row.get('enabled')
    if type(enabled) is not bool: raise ValueError('启用状态无效')
    status = _uint(row.get('status'), 4, '状态')
    flags = _uint(row.get('flags', 0), 255, '标志')
    reason = _uint(row.get('reason', 0), 255, '原因')
    spell = _uint(row.get('spellID', 0), 0xffffff, '技能身份')
    cooldown = _uint(row.get('cooldownID', 0), 0xffffff, '冷却身份')
    threshold = _uint(row.get('threshold', 0), 255, '阈值')
    if kind == 0 and (enabled or status != UNKNOWN or spell or cooldown): raise ValueError('空槽状态无效')
    if kind == KIND_AURA and not spell: raise ValueError('技能身份未知')
    if kind == KIND_CDM and not cooldown: raise ValueError('冷却身份未知')
    if not enabled and status != UNKNOWN: raise ValueError('停用槽不得产生有效状态')
    payload = [kind, int(enabled), status, flags, reason, *_triple(spell), *_triple(cooldown), threshold, 0]
    return bytes([*payload, *_checksum(payload, session, tick, revision, index)])


def decode_slot(data, session, tick, revision, index):
    """校验失败抛错，由调用方将槽位和对应派发资格置为未知。"""
    if not isinstance(data, (bytes, bytearray)) or len(data) != SLOT_BYTES: raise ValueError('槽位长度无效')
    payload = list(data[:13])
    _uint(session, 255, '会话'); _uint(tick, 255, '心跳')
    _uint(revision, 65535, '代次'); _uint(index, 31, '槽号')
    if tuple(data[13:]) != _checksum(payload, session, tick, revision, index): raise ValueError('槽位校验失败')
    if payload[12] != 0 or payload[1] not in (0, 1): raise ValueError('槽位字段无效')
    row = {'kind': payload[0], 'enabled': bool(payload[1]), 'status': payload[2], 'flags': payload[3], 'reason': payload[4],
           'spellID': (payload[5]<<16)|(payload[6]<<8)|payload[7], 'cooldownID': (payload[8]<<16)|(payload[9]<<8)|payload[10], 'threshold':payload[11]}
    if encode_slot(row, session, tick, revision, index) != bytes(data): raise ValueError('槽位语义无效')
    return row
