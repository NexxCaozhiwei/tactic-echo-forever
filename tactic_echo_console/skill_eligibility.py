"""TEFN 技能属性与单位范围资格的只读分类。"""

TRUE = 'TRUE'
FALSE = 'FALSE'
UNKNOWN = 'UNKNOWN'
NOT_APPLICABLE = 'NOT_APPLICABLE'

TARGET_PROFILES = frozenset(('self', 'enemy', 'friendly', 'unknown'))
SPELLBOOK_ROW_SOURCE = 'C_SpellBook'
TARGET_PROFILE_SOURCE = 'C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange'


def _public_boolean(value):
    return value if type(value) is bool else None


def _public_number(value):
    return value if type(value) in (int, float) and value >= 0 else None


def derive_target_profile(*, minimum, maximum, harmful, helpful=None, has_range=None):
    """只按公开API属性分类；有歧义的伤害范围或地面指向保持未知。"""
    minimum = _public_number(minimum)
    maximum = _public_number(maximum)
    harmful = _public_boolean(harmful)
    helpful = _public_boolean(helpful)
    has_range = _public_boolean(has_range)
    if minimum is None or maximum is None:
        return 'unknown'
    if has_range is not None and has_range != (minimum > 0 or maximum > 0):
        return 'unknown'
    # 沿用原版 Custom.Read 的公开 API 回退顺序。IsSelfBuff 表示效果作用范围，
    # 不表示施法目标，也不参与目标分类。
    if minimum == 0 and maximum == 0 and harmful is False:
        return 'self'
    if harmful is True:
        return 'enemy'
    if helpful is True and harmful is False:
        return 'friendly'
    # 效果目标类型不区分目标中心、自身中心与地面中心；后两者需明确配置。
    return 'unknown'


def metadata_target_profile(metadata, spell_id=None):
    """验证精确 SpellID、公开来源和独立目标属性质量。"""
    if not isinstance(metadata, dict):
        return 'unknown'
    if spell_id is not None and metadata.get('spellID') != spell_id:
        return 'unknown'
    if metadata.get('source') != SPELLBOOK_ROW_SOURCE:
        return 'unknown'
    if metadata.get('targetProfileQuality') != 'PUBLIC':
        return 'unknown'
    if metadata.get('targetProfileSource') != TARGET_PROFILE_SOURCE:
        return 'unknown'
    profile = metadata.get('targetProfile')
    if profile not in TARGET_PROFILES:
        return 'unknown'
    # 桌面端重算分类，避免 SavedVariables 中不一致的标签改变资格解释。
    derived = derive_target_profile(minimum=metadata.get('minRange'), maximum=metadata.get('maxRange'),
                                    harmful=metadata.get('harmful'), helpful=metadata.get('helpful'),
                                    has_range=metadata.get('hasRange'))
    return profile if derived == profile else 'unknown'


def status_from_boolean(value):
    if value is True:
        return TRUE
    if value is False:
        return FALSE
    return UNKNOWN


def player_only_effect_status(metadata, spell_id=None):
    """读取 IsSelfBuff 的效果范围语义；不把它当成施法目标类型。"""
    if (not isinstance(metadata,dict) or metadata.get('source')!=SPELLBOOK_ROW_SOURCE
            or (spell_id is not None and metadata.get('spellID')!=spell_id)):
        return UNKNOWN
    return status_from_boolean(metadata.get('selfBuff'))


def effect_relation(metadata, spell_id=None):
    """表述公开伤害／有益属性，不把它等同于施法目标或范围中心。"""
    if (not isinstance(metadata,dict) or metadata.get('source')!=SPELLBOOK_ROW_SOURCE
            or (spell_id is not None and metadata.get('spellID')!=spell_id)):
        return 'unknown'
    harmful=_public_boolean(metadata.get('harmful'))
    helpful=_public_boolean(metadata.get('helpful'))
    if harmful is True and helpful is False: return 'harmful'
    if helpful is True and harmful is False: return 'helpful'
    if harmful is True and helpful is True: return 'both'
    if harmful is False and helpful is False: return 'neither'
    return 'unknown'


def unit_range_eligibility(observed_in_range, metadata, spell_id=None, *, target_mode='auto', target_relation=None):
    """返回单位范围资格；原始范围值仍供用户显式策略条件读取。"""
    mode=target_mode.strip().lower() if isinstance(target_mode,str) else 'auto'
    if mode in ('self','ground'):
        # 沿用原版目标操作覆盖语义；这只表示当前单位距离不适用，
        # 不表示技能支持该目标操作，也不表示真实施法距离已确认。
        return NOT_APPLICABLE
    profile = metadata_target_profile(metadata, spell_id)
    relation_mode=mode if mode in ('enemy','friendly') else profile
    if relation_mode in ('enemy','friendly'):
        # 只在技能目标分类与当前单位关系相符时解释单位范围；不把错误目标的颜色当超距。
        expected=('enemy',) if relation_mode=='enemy' else ('friendly','self')
        if target_relation not in expected:
            return UNKNOWN
        if mode in ('enemy','friendly') and profile not in ('unknown',mode):
            return UNKNOWN
        return status_from_boolean(observed_in_range)
    if profile == 'self':
        return NOT_APPLICABLE
    if mode == 'auto' and profile == 'unknown':
        # 原始API颜色只说明“以当前单位查询所得的范围结果”，不能证明未知目标属性
        # 的技能适用单位目标范围。明确的FALSE保存在 raw_in_range 供显式用户条件使用。
        return UNKNOWN
    # 对已确认属于单位目标且目标关系明确的观察，原始 API 布尔值表示内／外；nil 保持未知。
    return status_from_boolean(observed_in_range)


def qualification_passes(value):
    """技能范围未知遵循TEFN已授权的未知不否决；明确False仍失败。"""
    return value in (TRUE, UNKNOWN, NOT_APPLICABLE)


def qualification_is_unknown(value):
    return value == UNKNOWN
