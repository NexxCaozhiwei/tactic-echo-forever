"""常用策略条件原位编辑；不转换未知或旧版字段。"""
import copy
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget
from PySide6.QtCore import Qt, QTimer
from shiboken6 import isValid
from strategy_validation import clean_condition
from condition_capabilities import CONDITION_CAPABILITIES, kind_status, validate_editor_identity
from band_selection import bands_for_kind
from .condition_dialog import (KINDS, NUMERIC, GROUPS, CDM_CATEGORIES, CDM_CATEGORY_NAMES,
    normalize_cdm_entries, cdm_identity_candidates)
from .band_range_picker import BandRangePicker
from .theme import PRIMARY_DARK, TEXT_MUTED, DANGER

EDITABLE={'kind','value','min','max','spellID','cdmSpellID','cooldownID','cdmCategory','target','radius','control','classification','creatureType'}

class InlineCondition(QWidget):
    def __init__(self,condition,commit,parent=None,cdm_entries=None,mode='priority',class_token=None,parent_spell_id=None):
        super().__init__(parent); self.condition=copy.deepcopy(condition); self.commit=commit; self.controls={}
        self.mode=mode; self.class_token=class_token; self.parent_spell_id=parent_spell_id
        self.cdm_entries=normalize_cdm_entries(cdm_entries); self.selected_cdm_entry=None; self.cdm_identity_edited=False
        # 窄侧栏改用「标签在上、控件在下」的字段块；最小／最大值同行并排。
        # 不再用右对齐长标签把输入框挤到远端。self.labels 记录控件到（标签, 块）的
        # 映射供显隐联动；self.controls 仍按原键供提交逻辑读取，外部属性名保持不变。
        root=QVBoxLayout(self)
        root.setContentsMargins(10,6,10,6); root.setSpacing(4)
        self.root=root; self.labels={}
        # 编辑区不再固定高度：压缩控件与行距，字号不超过工作表其它区域（section 10pt、muted 8pt）。
        self.setStyleSheet(
            'QWidget#fieldBlock { background: transparent; }'
            'QLabel#fieldLabel { font-size: 8pt; color: %s; }' % TEXT_MUTED +
            'QLineEdit, QComboBox { min-height: 22px; font-size: 9pt; padding: 2px 6px; }'
            'QLabel#inlineError { font-size: 8pt; color: %s; }' % DANGER +
            'QToolButton#sourceToggle { border: none; background: transparent; color: %s; font-size: 8pt; padding: 0; min-height: 16px; }' % PRIMARY_DARK)
        kind=condition.get('kind') if isinstance(condition,dict) else None
        if kind not in KINDS or set(condition)-EDITABLE:
            root.addWidget(QLabel('旧版或未知条件只读保留，可在原工作台查看。')); return
        self.current_kind=kind; self._loading=True
        self.kind=QComboBox()
        groups=dict(GROUPS)
        if not CONDITION_CAPABILITIES[kind]['creatable']: groups['旧配置兼容']=(kind,)
        for category,kinds in groups.items():
            for item in kinds:
                self.kind.addItem(category+' · '+KINDS[item],item)
                index=self.kind.count()-1; capability=CONDITION_CAPABILITIES[item]
                status,reason=kind_status(item,mode,class_token)
                self.kind.setItemData(index,'数据来源：%s。状态：%s。%s' % (capability['source'],status,reason),Qt.ItemDataRole.ToolTipRole)
                if not capability['creatable'] or status in ('CLASS_UNKNOWN','NOT_APPLICABLE','UNAVAILABLE_IN_MODE','UNSUPPORTED','LEGACY'):
                    self.kind.model().item(index).setEnabled(False)
        self.kind.setCurrentIndex(self.kind.findData(kind)); self._add_field('条件类型',self.kind)
        self.value=self._choice('value','状态',[('是 / 活动',True),('否 / 非活动',False)])
        # 最小／最大值是同一数值区间，同行并排、等宽，标签在各自输入框上方。
        self.minimum=self._make_line('min','不限')
        self.maximum=self._make_line('max','不限')
        self._add_range('层数范围（下限～上限，含边界）',self.minimum,self.maximum)
        self.band_picker=BandRangePicker(5)
        self._band_syncing=False
        self.band_picker.selection_changed.connect(self._band_selected)
        self.band_block=self._add_field('HP／MP 区间（连续多选）',self.band_picker)
        self.minimum.textChanged.connect(lambda _text:self._sync_band_picker())
        self.maximum.textChanged.connect(lambda _text:self._sync_band_picker())
        radius_options=list(CONDITION_CAPABILITIES['nearbyEnemies']['radius_options'])
        if condition.get('kind')=='nearbyEnemies' and condition.get('radius')==40: radius_options.append(40)
        self.radius=self._choice('radius','范围',[(str(n)+' 码',n) for n in radius_options])
        if condition.get('kind')=='nearbyEnemies' and condition.get('radius')==40:
            self.radius.setItemText(self.radius.findData(40),'40 码（旧配置保留；缺少观察数据）')
            self.radius.model().item(self.radius.findData(40)).setEnabled(False)
        self.target=self._choice('target','目标',[('敌对','enemy'),('友方','friendly'),('自身','self'),('无目标','none'),('中立','neutral')])
        self.control=self._choice('control','失控类型',[('任意','any'),('昏迷','stun'),('恐惧','fear'),('迷惑','confuse')])
        self.classification=self._choice('classification','目标分类',[(label,value) for value,label in CONDITION_CAPABILITIES['targetClassification']['values']])
        self.creature_type=self._choice('creatureType','目标生物类型',[(label,value) for value,label in CONDITION_CAPABILITIES['targetCreatureType']['values']])
        self.identity=self._line('spellID','观察 SpellID（非派发技能）','精确光环或兼容观察身份')
        self.cdm_identity=self._line('cdmSpellID','CDM 提示框里的 SpellID','输入游戏 CDM 提示框显示的 SpellID')
        self.cdm_identity.textEdited.connect(lambda _text: setattr(self,'cdm_identity_edited',True))
        self.cdm_choice=QComboBox(); self.cdm_choice.addItem('从当前 AP 的 CDM 观察项选择…',None)
        self.cdm_choice.activated.connect(self._select_cdm_entry); self._add_field('选择当前 CDM 项',self.cdm_choice)
        self.cooldown_id=self._line('cooldownID','CDM 冷却 ID（内部）','自动匹配')
        self.cdm_category=self._choice('cdmCategory','CDM 分类',CDM_CATEGORIES)
        for key,widget in (('value',self.value),('min',self.minimum),('max',self.maximum),('radius',self.radius),('target',self.target),('control',self.control),('classification',self.classification),('creatureType',self.creature_type),('spellID',self.identity),('cdmSpellID',self.cdm_identity),('cooldownID',self.cooldown_id),('cdmCategory',self.cdm_category)):
            source_key='min' if key=='min' else 'max' if key=='max' else key
            if isinstance(widget,QLineEdit):
                if condition.get(source_key) is not None: widget.setText(str(condition[source_key]))
            elif condition.get(source_key) is not None:
                index=widget.findData(condition[source_key]); widget.setCurrentIndex(index if index>=0 else -1)
        # 校验错误紧邻字段常驻；长来源说明折叠，默认收起，不再常驻挤占表单空间。
        self.message=QLabel(''); self.message.setObjectName('inlineError'); self.message.setWordWrap(True)
        self.root.addWidget(self.message)
        self.source_toggle=QToolButton(); self.source_toggle.setObjectName('sourceToggle')
        self.source_toggle.setCheckable(True); self.source_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.source_toggle.setArrowType(Qt.ArrowType.RightArrow); self.source_toggle.setText('数据来源与限制')
        self.source_toggled=False
        self.source_toggle.toggled.connect(self._toggle_source); self.root.addWidget(self.source_toggle)
        self.source_note=QLabel(''); self.source_note.setWordWrap(True); self.source_note.setObjectName('fieldLabel')
        self.source_note.setVisible(False); self.root.addWidget(self.source_note)
        if kind=='auraPresence':
            status,reason=kind_status(kind,mode,class_token)
            self.source_note.setText('数据来源：TEFN NATIVE_VISUAL／OBSERVATION_ONLY；状态：%s。不填层数＝存在性；填最小／最大层数＝按同 ID 连续阈值 1..N 聚合的层数判断。%s' % (status,reason))
        elif kind in ('cdmBuff','cdmCooldown'):
            self._update_capability_message(kind)
        else:
            self._update_capability_message(kind)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._loading=False
        self._show_fields(kind)

    def _add_field(self,title,control):
        """标签在上、控件在下的字段块；返回块容器供显隐联动。"""
        block=QWidget(); block.setObjectName('fieldBlock')
        box=QVBoxLayout(block); box.setContentsMargins(0,0,0,0); box.setSpacing(2)
        label=QLabel(title); label.setObjectName('fieldLabel'); label.setWordWrap(True)
        box.addWidget(label); box.addWidget(control)
        self.root.addWidget(block); self.labels[control]=(label,block)
        return block

    def _add_range(self,title,minimum,maximum):
        """数值上下限同行并排、等宽；外层保留一个总标签。"""
        block=QWidget(); block.setObjectName('fieldBlock')
        box=QVBoxLayout(block); box.setContentsMargins(0,0,0,0); box.setSpacing(2)
        caption=QLabel(title); caption.setObjectName('fieldLabel'); box.addWidget(caption)
        row=QWidget(); cells=QHBoxLayout(row); cells.setContentsMargins(0,0,0,0); cells.setSpacing(6)
        for control,label_text in ((minimum,'最小值'),(maximum,'最大值')):
            cell=QWidget(); cell_box=QVBoxLayout(cell); cell_box.setContentsMargins(0,0,0,0); cell_box.setSpacing(1)
            lab=QLabel(label_text); lab.setObjectName('fieldLabel')
            cell_box.addWidget(lab); cell_box.addWidget(control); cells.addWidget(cell)
        box.addWidget(row); self.root.addWidget(block)
        self.range_block=block
        return block

    def _line(self,key,title,placeholder):
        control=QLineEdit(); control.setPlaceholderText(placeholder)
        # editingFinished 在 QLineEdit::focusOutEvent 内同步发出。原连接在槽中调用
        # commit → refresh_rows → QScrollArea.setWidget 同步销毁本编辑器，使
        # focusOutEvent 返回后继续访问已释放控件（0xc0000005）。改为排入事件循环，
        # 让焦点事件完整退出后再提交；isValid 守卫避免延迟回调命中已销毁控件。
        control.editingFinished.connect(self._queue_apply)
        self.controls[key]=control; self._add_field(title,control); return control

    def _make_line(self,key,placeholder):
        control=QLineEdit(); control.setPlaceholderText(placeholder)
        control.editingFinished.connect(self._queue_apply)
        self.controls[key]=control; return control

    def _toggle_source(self,checked):
        self.source_toggled=checked
        self.source_toggle.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
        self.source_note.setVisible(checked)

    def _queue_apply(self):
        if isValid(self): QTimer.singleShot(0,self._apply_when_valid)

    def _apply_when_valid(self):
        if isValid(self): self.apply()

    def _read_numeric(self,key):
        text=self.controls[key].text().strip()
        if not text: return None
        try:
            number=float(text)
            return int(number) if number.is_integer() else number
        except ValueError:
            return None

    def _sync_band_picker(self):
        if self._band_syncing: return
        count=bands_for_kind(getattr(self,'current_kind',None))
        if count: self.band_picker.set_bounds(self._read_numeric('min'),self._read_numeric('max'))

    def _band_selected(self,minimum,maximum):
        # 写回 min/max 时阻断 textChanged，避免同步回 picker 覆盖本次选择或清空后重新全选。
        self._band_syncing=True
        try:
            self.minimum.setText('' if minimum is None else str(minimum))
            self.maximum.setText('' if maximum is None else str(maximum))
        finally:
            self._band_syncing=False
        self._queue_apply()

    def _show_fields(self,kind):
        numeric=kind in NUMERIC
        is_cdm=kind in ('cdmCooldown','cdmBuff')
        same_kind=kind==self.condition.get('kind')
        legacy_id=kind in ('auraPresence','learned','succeeded','cdmStacks')
        # auraPresence 双模：状态下拉与 min/max 同显，按是否填写层数择一。
        value_visible=(kind not in NUMERIC or kind=='auraPresence') and kind not in ('targetType','targetClassification','targetCreatureType')
        visible={self.value:value_visible,
            self.radius:kind=='nearbyEnemies',self.target:kind=='targetType',
            self.control:kind=='lossOfControl',
            self.classification:kind=='targetClassification',self.creature_type:kind=='targetCreatureType',
            self.identity:legacy_id,
            self.cdm_identity:is_cdm,self.cdm_choice:is_cdm,
            self.cooldown_id:False,self.cdm_category:False}
        if is_cdm: self._refresh_cdm_choices(kind)
        # 块与控件同步显隐：apply() 以控件 isHidden() 判定跳过字段，
        # 而 isHidden() 只看控件自身是否被显式隐藏，不看祖先，故两者都要设置。
        self.range_block.setVisible(numeric)
        self.minimum.setVisible(numeric); self.maximum.setVisible(numeric)
        band_count=bands_for_kind(kind)
        if band_count:
            if self.band_picker.count != band_count: self.band_picker.rebuild(band_count)
            self.band_picker.set_bounds(self._read_numeric('min'),self._read_numeric('max'))
        band_label_widget=self.labels.get(self.band_picker,(None,None))[0]
        if band_label_widget:
            band_label_widget.setText('连击点区间（0～5 连续多选）' if band_count == 6 else 'HP／MP 区间（连续多选）')
        self.band_block.setVisible(band_count is not None)
        self.band_picker.setVisible(band_count is not None)
        for widget,show in visible.items():
            block=self.labels.get(widget)
            if block and block[1]: block[1].setVisible(show)
            widget.setVisible(show)

    def _kind_changed(self,index):
        kind=self.kind.currentData()
        if kind not in KINDS: return
        if not self._loading and kind!=self.current_kind:
            self.current_kind=kind
            self.minimum.clear(); self.maximum.clear(); self.identity.clear(); self.cooldown_id.clear(); self.cdm_category.setCurrentIndex(-1)
            for widget in (self.value,self.radius,self.target,self.control,self.classification,self.creature_type): widget.setCurrentIndex(-1)
            self._update_capability_message(kind)
        self._show_fields(kind)
    def _update_capability_message(self,kind):
        if not hasattr(self,'source_note'): return
        capability=CONDITION_CAPABILITIES.get(kind)
        if not capability: self.source_note.setText('未知条件只保留原配置，当前不能求值。'); return
        status,reason=kind_status(kind,self.mode,self.class_token)
        text='数据来源：%s。状态：%s。%s' % (capability['source'],status,reason)
        if kind in ('cdmBuff','cdmCooldown'):
            sid_text=self.cdm_identity.text().strip() if hasattr(self,'cdm_identity') else ''
            if sid_text:
                try: matches=cdm_identity_candidates(int(sid_text),self.cdm_entries,kind)
                except ValueError: matches=[]
                dependency=('TEFN 已启用唯一观察项：分类 %s／冷却 ID %s。' % (CDM_CATEGORY_NAMES[matches[0]['category']],matches[0]['cooldownID'])
                            if len(matches)==1 else '缺少唯一匹配的已启用 TEFN 观察项；预览保持 UNKNOWN。')
            else: dependency='需要唯一匹配的已启用 TEFN 观察项；预览保持 UNKNOWN。'
            text+=' '+dependency+' 原生视觉仍保留 NATIVE_VISUAL 来源和质量。'
        elif kind=='nearbyEnemies':
            text+='可创建半径：'+ '、'.join(str(value) for value in capability['radius_options'])+' 码。'
        self.source_note.setText(text)
    def _refresh_cdm_choices(self,kind):
        allowed=(2,3) if kind=='cdmBuff' else (0,1)
        selected=self.selected_cdm_entry
        self.cdm_choice.blockSignals(True); self.cdm_choice.clear()
        self.cdm_choice.addItem('从当前 AP 的 CDM 观察项选择…',None); selected_index=0
        for row in self.cdm_entries:
            if row['category'] not in allowed: continue
            name=(row.get('name')+' · ') if row.get('name') else ''
            slot=('槽 %s · ' % row['index']) if row.get('index') is not None else ''
            self.cdm_choice.addItem('%s%sSpellID %s · %s' % (slot,name,row['spellID'],CDM_CATEGORY_NAMES[row['category']]),row)
            if selected and row==selected: selected_index=self.cdm_choice.count()-1
        self.cdm_choice.setCurrentIndex(selected_index)
        self.selected_cdm_entry=self.cdm_choice.itemData(selected_index) if selected_index else None
        self.cdm_choice.blockSignals(False)
    def _select_cdm_entry(self,index):
        entry=self.cdm_choice.itemData(index)
        if not isinstance(entry,dict): return
        self.selected_cdm_entry=entry; self.cdm_identity_edited=True
        self.cdm_identity.setText(str(entry['spellID'])); self.apply()
    def _choice(self,key,title,options):
        control=QComboBox()
        for label,value in options: control.addItem(label,value)
        control.setCurrentIndex(-1); control.activated.connect(self.apply); self.controls[key]=control; self._add_field(title,control); return control
    def apply(self,*args):
        # 只读的旧版／未知条件走早返回分支构造，没有 current_kind，不应提交。
        if not getattr(self,'current_kind',None): return
        candidate=copy.deepcopy(self.condition) if self.current_kind==self.condition.get('kind') else {'kind':self.current_kind}
        try:
            capability=CONDITION_CAPABILITIES[self.current_kind]
            status,limitation=kind_status(self.current_kind,self.mode,self.class_token)
            if (not capability['creatable'] or status in ('CLASS_UNKNOWN','NOT_APPLICABLE','UNAVAILABLE_IN_MODE','UNSUPPORTED','LEGACY')) and self.current_kind!=self.condition.get('kind'):
                raise ValueError(limitation or '当前模式不支持新建该条件。')
            candidate['kind']=self.current_kind
            for key,widget in self.controls.items():
                if widget.isHidden(): continue
                if isinstance(widget,QComboBox):
                    value=widget.currentData()
                    if value is None:
                        # 光环双模：层数模式下状态下拉可留空，由下方择一逻辑决定。
                        if key=='value' and self.current_kind=='auraPresence': continue
                        raise ValueError('请选择'+key)
                    candidate[key]=value
                else:
                    value=widget.text().strip()
                    if not value: candidate.pop(key,None); continue
                    number=float(value)
                    if key in ('spellID','cdmSpellID') and not number.is_integer(): raise ValueError('技能 ID 必须为整数')
                    candidate[key]=int(number) if number.is_integer() else number
            if (candidate.get('kind')=='nearbyEnemies' and candidate.get('radius') not in capability['radius_options']
                    and not (self.condition.get('kind')=='nearbyEnemies' and self.condition.get('radius')==candidate.get('radius'))):
                raise ValueError('该半径没有对应的公开观察页；旧配置可以保留，但不能新建。')
            cdm_kind=candidate.get('kind') in ('cdmBuff','cdmCooldown')
            original_cdm_spell=self.condition.get('cdmSpellID') if isinstance(self.condition,dict) else None
            typed_cdm_spell=self.cdm_identity.text().strip()
            resolve_cdm=(cdm_kind and bool(typed_cdm_spell) and
                (candidate.get('kind')!=self.condition.get('kind') or original_cdm_spell is None or
                 typed_cdm_spell!=str(original_cdm_spell) or self.cdm_identity_edited))
            if resolve_cdm:
                sid=int(typed_cdm_spell)
                candidate['cdmSpellID']=sid; candidate.pop('spellID',None)
                selected=self.selected_cdm_entry
                matches=cdm_identity_candidates(sid,self.cdm_entries,candidate['kind'])
                if selected and selected.get('spellID')==sid and selected.get('category') in ((2,3) if candidate['kind']=='cdmBuff' else (0,1)):
                    exact=[entry for entry in matches
                           if entry['category']==selected['category']
                           and entry['cooldownID']==selected['cooldownID']]
                    if len(exact)!=1:
                        raise ValueError('当前 TEFN 存在重复的完全相同 CDM 身份，无法唯一关联。')
                    entry=selected
                elif len(matches)==1: entry=matches[0]
                elif len(matches)>1: raise ValueError('该 SpellID 对应多个当前 CDM 项，请从列表中选择具体项目。')
                else: entry=None
                candidate.pop('cooldownID',None); candidate.pop('cdmCategory',None)
                if entry:
                    candidate['cooldownID']=entry['cooldownID']; candidate['cdmCategory']=entry['category']
            if candidate.get('kind')=='auraPresence':
                if candidate.get('spellID') is None:
                    raise ValueError('光环条件需要明确的观察 SpellID；不会按当前派发技能推断。')
                # 双模择一：填写层数时按范围求值并移除状态值；未填时保留状态值走存在性。
                if 'min' in candidate or 'max' in candidate:
                    candidate.pop('value',None)
                elif 'value' not in candidate:
                    raise ValueError('光环条件请填写最小／最大层数，或选择存在状态。')
            if candidate.get('kind') in ('cdmBuff','cdmCooldown') and not any(
                    candidate.get(key) is not None for key in ('cooldownID','cdmSpellID','spellID')):
                raise ValueError('CDM 条件需要明确的观察身份；不会按当前派发技能推断。')
            validate_editor_identity(candidate,self.parent_spell_id,self.condition)
            clean_condition(candidate)
            if candidate!=self.condition:
                self.condition=copy.deepcopy(candidate)
                self.commit(candidate)
                return
            self.message.setText('')
        except (ValueError,TypeError,OverflowError) as exc: self.message.setText(str(exc))
