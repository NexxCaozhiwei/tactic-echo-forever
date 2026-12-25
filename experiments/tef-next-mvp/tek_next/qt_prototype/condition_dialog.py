"""按已有模型编辑条件，未知条件只读并由原数据保留。"""
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QMessageBox, QLabel, QCompleter
from PySide6.QtCore import Qt
from strategy_validation import clean_condition
from condition_capabilities import CONDITION_CAPABILITIES, kind_status, EDITOR_GROUPS, validate_editor_identity
from band_selection import bands_for_kind
from .band_range_picker import BandRangePicker

KINDS={kind:item['name'] for kind,item in CONDITION_CAPABILITIES.items() if kind!='rangedEnemies'}
NUMERIC={kind for kind,item in CONDITION_CAPABILITIES.items() if 'min' in item['parameters'] or 'max' in item['parameters']}
GROUPS=EDITOR_GROUPS
CDM_CATEGORIES=(('核心冷却',0),('功能冷却',1),('增益图标',2),('增益条',3))
CDM_CATEGORY_NAMES=dict((value,text) for text,value in CDM_CATEGORIES)

def normalize_cdm_entries(entries):
    result=[]
    if not isinstance(entries,(list,tuple)): return result
    for row in entries:
        if not isinstance(row,dict): continue
        category=row.get('category',row.get('flags'))
        cooldown_id=row.get('cooldownID')
        spell_id=row.get('spellID')
        if (type(category) is not int or category not in range(4) or
                type(cooldown_id) is not int or cooldown_id<=0 or
                type(spell_id) is not int or spell_id<=0): continue
        result.append({'category':category,'cooldownID':cooldown_id,'spellID':spell_id,
                       'enabled':row.get('enabled') is True,
                       'index':row.get('index') if type(row.get('index')) is int else None,
                       'name':row.get('name') if isinstance(row.get('name'),str) else None})
    return result

def cdm_identity_candidates(spell_id,entries,kind):
    allowed=(2,3) if kind=='cdmBuff' else (0,1)
    normalized=normalize_cdm_entries(entries); linked={}
    for row in normalized:
        linked.setdefault((row['category'],row['cooldownID']),set()).add(row['spellID'])
    return [row for row in normalized
            if row['spellID']==spell_id and row['category'] in allowed
            and row['enabled'] is True
            and linked[(row['category'],row['cooldownID'])]=={spell_id}]

DESCRIPTIONS={kind:'数据来源：%s。状态：%s。适用模式：%s。%s' % (
    item['source'],item['status'],'、'.join(item['modes']) if item['modes'] else '无',item['reason'] or '')
    for kind,item in CONDITION_CAPABILITIES.items() if kind!='rangedEnemies'}

class ConditionDialog(QDialog):
    def __init__(self,parent,condition=None,cdm_entries=None,mode='priority',class_token=None,parent_spell_id=None):
        super().__init__(parent); self.setWindowTitle('策略条件'); self.original=condition; self.result_condition=None
        self.mode=mode; self.class_token=class_token; self.parent_spell_id=parent_spell_id
        self.cdm_entries=normalize_cdm_entries(cdm_entries); self.selected_cdm_entry=None; self.identity_edited=False
        form=QFormLayout(self); self.kind=QComboBox(); self.kind.addItem('搜索或选择条件…',None); self.kind.setEditable(True); self.kind.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        groups=dict(GROUPS)
        if isinstance(condition,dict) and condition.get('kind') in KINDS and not CONDITION_CAPABILITIES[condition['kind']]['creatable']:
            groups['旧配置兼容']=(condition['kind'],)
        for category,kinds in groups.items():
            for key in kinds:
                self.kind.addItem(category+' · '+KINDS[key],key)
                index=self.kind.count()-1
                status,reason=kind_status(key,mode,class_token)
                self.kind.setItemData(index,DESCRIPTIONS[key]+' '+reason,Qt.ItemDataRole.ToolTipRole)
                if not CONDITION_CAPABILITIES[key]['creatable'] or status in ('CLASS_UNKNOWN','NOT_APPLICABLE','UNAVAILABLE_IN_MODE','UNSUPPORTED','LEGACY'):
                    self.kind.model().item(index).setEnabled(False)
        completer=QCompleter([self.kind.itemText(i) for i in range(1,self.kind.count())],self); completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); completer.setFilterMode(Qt.MatchFlag.MatchContains); self.kind.setCompleter(completer)
        self.description=QLabel('条件按类别整理；输入名称可搜索。未知条件会原样保留，但不能在此新建。'); self.description.setWordWrap(True)
        self.value=QComboBox(); self.value.addItem('是 / 活动',True); self.value.addItem('否 / 非活动',False)
        self.minimum=QLineEdit(); self.maximum=QLineEdit(); self.radius=QComboBox()
        self.band_picker=BandRangePicker(5)
        self._band_syncing=False
        self.band_picker.selection_changed.connect(self._band_selected)
        self.minimum.textChanged.connect(lambda _text:self._sync_band_picker())
        self.maximum.textChanged.connect(lambda _text:self._sync_band_picker())
        for n in CONDITION_CAPABILITIES['nearbyEnemies']['radius_options']: self.radius.addItem(str(n)+' 码',n)
        if isinstance(condition,dict) and condition.get('kind')=='nearbyEnemies' and condition.get('radius')==40:
            self.radius.addItem('40 码（旧配置保留；缺少观察数据）',40)
            self.radius.model().item(self.radius.count()-1).setEnabled(False)
        self.identity=QLineEdit(); self.identity.setPlaceholderText('输入游戏 CDM 提示框中的 SpellID')
        self.dependency=QLabel(''); self.dependency.setWordWrap(True)
        self.cdm_choice=QComboBox(); self.cdm_choice.addItem('从当前 AP 的 CDM 观察项选择…',None)
        for row in self.cdm_entries:
            name=(row.get('name')+' · ') if row.get('name') else ''
            slot=('槽 %s · ' % row['index']) if row.get('index') is not None else ''
            label='%s%sSpellID %s · %s' % (slot,name,row['spellID'],CDM_CATEGORY_NAMES[row['category']])
            self.cdm_choice.addItem(label,row)
        self.cooldown_id=QLineEdit(); self.cooldown_id.setPlaceholderText('精确 CDM 冷却 ID')
        self.cdm_category=QComboBox(); self.cdm_category.addItem('选择 CDM 分类…',None)
        for text,value in CDM_CATEGORIES: self.cdm_category.addItem(text,value)
        self.target=QComboBox()
        for text,value in (('敌对','enemy'),('友方','friendly'),('自身','self'),('无目标','none'),('中立','neutral')): self.target.addItem(text,value)
        self.control=QComboBox()
        for text,value in (('任意','any'),('昏迷','stun'),('恐惧','fear'),('迷惑','confuse')): self.control.addItem(text,value)
        self.classification=QComboBox()
        for value,label in CONDITION_CAPABILITIES['targetClassification']['values']: self.classification.addItem(label,value)
        self.creature_type=QComboBox()
        for value,label in CONDITION_CAPABILITIES['targetCreatureType']['values']: self.creature_type.addItem(label,value)
        for name,widget in (('条件类型',self.kind),('说明',self.description),('状态',self.value),('HP／MP 区间（连续多选）',self.band_picker),('最小值',self.minimum),('最大值',self.maximum),('范围',self.radius)): form.addRow(name,widget)
        self.band_label=form.labelForField(self.band_picker)
        form.addRow('观察 SpellID（非派发技能）',self.identity)
        self.identity_label=form.labelForField(self.identity)
        form.addRow('TEFN 观察依赖',self.dependency)
        form.addRow('选择当前 CDM 项',self.cdm_choice)
        for name,widget in (('CDM 冷却 ID（内部）',self.cooldown_id),('CDM 分类（内部）',self.cdm_category),('目标类型',self.target),('失控类型',self.control),('目标分类',self.classification),('目标生物类型',self.creature_type)): form.addRow(name,widget)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(self.accept_checked); buttons.rejected.connect(self.reject); form.addRow(buttons)
        self.kind.currentIndexChanged.connect(self.update_fields)
        self.cdm_choice.activated.connect(self.select_cdm_entry)
        self.identity.textEdited.connect(self.clear_cdm_selection)
        self.identity.textChanged.connect(lambda _text:self.update_cdm_dependency())
        if condition and condition.get('kind') in KINDS:
            self.kind.setCurrentIndex(self.kind.findData(condition['kind'])); self.kind.setEnabled(False)
            input_spell=condition.get('cdmSpellID') if condition.get('kind') in ('cdmCooldown','cdmBuff') else condition.get('spellID')
            if condition.get('kind') in ('cdmCooldown','cdmBuff') and input_spell is None:
                input_spell=condition.get('spellID')
            for key,widget in (('min',self.minimum),('max',self.maximum),('cooldownID',self.cooldown_id)):
                if condition.get(key) is not None: widget.setText(str(condition[key]))
            if input_spell is not None: self.identity.setText(str(input_spell))
            for key,widget in (('value',self.value),('target',self.target),('control',self.control),('radius',self.radius),('cdmCategory',self.cdm_category),('classification',self.classification),('creatureType',self.creature_type)):
                if condition.get(key) is not None:
                    i=widget.findData(condition[key]); widget.setCurrentIndex(i if i>=0 else -1)
            for i in range(1,self.cdm_choice.count()):
                entry=self.cdm_choice.itemData(i)
                if entry and entry['spellID']==input_spell and entry['category']==condition.get('cdmCategory') and entry['cooldownID']==condition.get('cooldownID'):
                    self.cdm_choice.setCurrentIndex(i); self.selected_cdm_entry=entry; break
        self.update_fields()
    def select_cdm_entry(self,index):
        entry=self.cdm_choice.itemData(index)
        if not isinstance(entry,dict): return
        self.selected_cdm_entry=entry
        self.identity_edited=True
        self.identity.setText(str(entry['spellID']))
    def clear_cdm_selection(self,text):
        self.identity_edited=True
        entry=self.selected_cdm_entry
        if entry and text.strip()!=str(entry.get('spellID')): self.selected_cdm_entry=None
    def refresh_cdm_choices(self,kind):
        allowed=(2,3) if kind=='cdmBuff' else (0,1)
        selected=self.selected_cdm_entry
        self.cdm_choice.blockSignals(True)
        self.cdm_choice.clear(); self.cdm_choice.addItem('从当前 AP 的 CDM 观察项选择…',None)
        selected_index=0
        for row in self.cdm_entries:
            if row['category'] not in allowed: continue
            name=(row.get('name')+' · ') if row.get('name') else ''
            slot=('槽 %s · ' % row['index']) if row.get('index') is not None else ''
            label='%s%sSpellID %s · %s' % (slot,name,row['spellID'],CDM_CATEGORY_NAMES[row['category']])
            self.cdm_choice.addItem(label,row)
            if selected and row==selected: selected_index=self.cdm_choice.count()-1
        self.cdm_choice.setCurrentIndex(selected_index)
        self.selected_cdm_entry=self.cdm_choice.itemData(selected_index) if selected_index else None
        self.cdm_choice.blockSignals(False)
    def _read_numeric(self,widget):
        text=widget.text().strip()
        if not text: return None
        try:
            number=float(text)
            return int(number) if number.is_integer() else number
        except ValueError:
            return None
    def _sync_band_picker(self):
        if self._band_syncing: return
        count=bands_for_kind(self.kind.currentData())
        if count:
            if self.band_picker.count != count: self.band_picker.rebuild(count)
            self.band_picker.set_bounds(self._read_numeric(self.minimum),self._read_numeric(self.maximum))
    def _band_selected(self,minimum,maximum):
        # 写回数值时阻断 textChanged，避免同步回 picker 覆盖本次选择或清空后重新全选。
        self._band_syncing=True
        try:
            self.minimum.setText('' if minimum is None else str(minimum))
            self.maximum.setText('' if maximum is None else str(maximum))
        finally:
            self._band_syncing=False
    def update_fields(self):
        kind=self.kind.currentData(); form=self.layout()
        self.description.setText(DESCRIPTIONS.get(kind,'请选择一个条件类型。') if kind is not None else '条件按类别整理；输入名称可搜索。未知条件会原样保留，但不能在此新建。')
        is_cdm=kind in ('cdmCooldown','cdmBuff')
        legacy_id=kind in ('auraPresence','learned','succeeded','cdmStacks')
        # isVisible() 返回 false 时也可能只是父对话框尚未显示；保留字段语义用显式条件状态判断。
        self.identity_active=legacy_id
        if is_cdm: self.refresh_cdm_choices(kind)
        self.update_cdm_dependency()
        identity_visible=legacy_id or is_cdm
        label=self.layout().labelForField(self.identity)
        if label: label.setText('CDM 提示框里的 SpellID' if is_cdm else '观察 SpellID（非派发技能）')
        # auraPresence 采用双模：不填层数时为存在性（状态下拉），填层数时为范围判断。
        # 因此状态下拉与 min/max 同时显示，由保存逻辑按是否填写层数择一。
        value_visible=kind is not None and (kind not in NUMERIC or kind=='auraPresence') and kind not in ('targetType','targetClassification','targetCreatureType')
        band_count=bands_for_kind(kind)
        if band_count:
            if self.band_picker.count != band_count: self.band_picker.rebuild(band_count)
            self.band_picker.set_bounds(self._read_numeric(self.minimum),self._read_numeric(self.maximum))
        self.band_picker.setVisible(band_count is not None)
        if self.band_label:
            self.band_label.setText('连击点区间（0～5 连续多选）' if band_count == 6 else 'HP／MP 区间（连续多选）')
            self.band_label.setVisible(band_count is not None)
        for widget,visible in ((self.value,value_visible),(self.minimum,kind in NUMERIC),(self.maximum,kind in NUMERIC),(self.radius,kind=='nearbyEnemies'),(self.identity,identity_visible),(self.cdm_choice,is_cdm),(self.cooldown_id,False),(self.cdm_category,False),(self.target,kind=='targetType'),(self.control,kind=='lossOfControl'),(self.classification,kind=='targetClassification'),(self.creature_type,kind=='targetCreatureType')):
            widget.setVisible(visible); form.labelForField(widget).setVisible(visible)
        self.dependency.setVisible(is_cdm); form.labelForField(self.dependency).setVisible(is_cdm)
    def update_cdm_dependency(self):
        kind=self.kind.currentData() if hasattr(self,'kind') else None
        if kind not in ('cdmBuff','cdmCooldown') or not hasattr(self,'dependency'): return
        text=self.identity.text().strip() if hasattr(self,'identity') else ''
        if not text:
            self.dependency.setText('需要 TEFN 当前已启用的 CDM 观察项。没有唯一匹配项时，条件可保留，但预览会是 UNKNOWN。')
            return
        try: sid=int(text)
        except ValueError:
            self.dependency.setText('提示框 SpellID 尚未成为有效整数；需要 TEFN 当前已启用的精确观察项。'); return
        matches=cdm_identity_candidates(sid,self.cdm_entries,kind)
        if len(matches)==1:
            entry=matches[0]
            self.dependency.setText('已找到唯一启用的 TEFN 观察项：%s／CDM 冷却 ID %s。' % (
                CDM_CATEGORY_NAMES[entry['category']],entry['cooldownID']))
        elif matches:
            self.dependency.setText('TEFN 当前存在多个相同提示框 SpellID 的观察项；必须在列表中选择唯一项，否则预览为 UNKNOWN。')
        else:
            self.dependency.setText('未找到唯一启用的 TEFN CDM 观察项。配置前可保存，但该条件在 AP 中保持 UNKNOWN。')
    def accept_checked(self):
        kind=self.kind.currentData()
        if kind is None: QMessageBox.warning(self,'条件无效','请选择条件类型。'); return
        try:
            capability=CONDITION_CAPABILITIES[kind]
            status,limitation=kind_status(kind,self.mode,self.class_token)
            if (not capability['creatable'] or status in ('CLASS_UNKNOWN','NOT_APPLICABLE','UNAVAILABLE_IN_MODE','UNSUPPORTED','LEGACY')) and not (
                    isinstance(self.original,dict) and self.original.get('kind')==kind):
                raise ValueError(limitation or '当前条件未开放新建。')
            result={'kind':kind}
            if kind in NUMERIC:
                for key,field in (('min',self.minimum),('max',self.maximum)):
                    if field.text().strip():
                        n=float(field.text()); result[key]=int(n) if n.is_integer() else n
                if kind=='nearbyEnemies': result['radius']=self.radius.currentData()
                if (kind=='nearbyEnemies' and result.get('radius') not in capability['radius_options']
                        and not (isinstance(self.original,dict) and self.original.get('radius')==result.get('radius'))):
                    raise ValueError('该半径没有对应的公开观察页；旧配置可以保留，但不能新建。')
                if kind=='auraPresence' and 'min' not in result and 'max' not in result:
                    # 未填层数则退回存在性语义，沿用状态下拉的值。
                    result['value']=self.value.currentData()
            elif kind=='targetType': result['target']=self.target.currentData()
            elif kind=='targetClassification': result['classification']=self.classification.currentData()
            elif kind=='targetCreatureType': result['creatureType']=self.creature_type.currentData()
            else:
                result['value']=self.value.currentData()
                if kind=='lossOfControl': result['control']=self.control.currentData()
            if kind in ('cdmCooldown','cdmBuff'):
                text=self.identity.text().strip()
                if text and (self.original is None or self.identity_edited):
                    sid=int(text); result['cdmSpellID']=sid
                    selected=self.selected_cdm_entry
                    matches=cdm_identity_candidates(sid,self.cdm_entries,kind)
                    if selected and selected.get('spellID')==sid and selected.get('category') in ((2,3) if kind=='cdmBuff' else (0,1)):
                        exact=[candidate for candidate in matches
                               if candidate['category']==selected['category']
                               and candidate['cooldownID']==selected['cooldownID']]
                        if len(exact)!=1:
                            raise ValueError('当前 TEFN 存在重复的完全相同 CDM 身份，无法唯一关联。')
                        entry=selected
                    elif len(matches)==1:
                        entry=matches[0]
                    elif len(matches)>1:
                        raise ValueError('该 SpellID 对应多个当前 CDM 项，请从列表中选择具体项目。')
                    else: entry=None
                    if entry:
                        result['cdmCategory']=entry['category']; result['cooldownID']=entry['cooldownID']
                elif isinstance(self.original,dict):
                    # 编辑旧条件时保留已有精确身份；只有用户输入提示框 SpellID 才转换身份。
                    for key in ('cdmCategory','cooldownID','cdmSpellID','spellID'):
                        if self.original.get(key) is not None: result[key]=self.original[key]
                else:
                    raise ValueError('请输入 CDM 提示框里的 SpellID，或从当前 AP 目录选择条目。')
            elif kind in ('auraPresence','learned','succeeded'):
                if self.identity.text().strip(): result['spellID']=int(self.identity.text())
            if kind=='auraPresence' and 'spellID' not in result:
                raise ValueError('光环条件需要明确的观察 SpellID；不会按当前派发技能推断。')
            if kind in ('cdmCooldown','cdmBuff'):
                if not any(key in result for key in ('cdmSpellID','spellID','cooldownID')):
                    raise ValueError('请选择 CDM 观察项；CDM 身份与派发技能身份相互独立。')
            validate_editor_identity(result,self.parent_spell_id,self.original)
            clean_condition(result)
            if self.original:
                extra=set(self.original)-set(result)-{'value','min','max','spellID','cdmSpellID','cooldownID','cdmCategory','target','radius','control','classification','creatureType'}
                if extra: raise ValueError('条件包含旧版或未知字段，请在原工作台编辑。')
            self.result_condition=result; self.accept()
        except (ValueError,TypeError) as exc: QMessageBox.warning(self,'条件无效',str(exc))
