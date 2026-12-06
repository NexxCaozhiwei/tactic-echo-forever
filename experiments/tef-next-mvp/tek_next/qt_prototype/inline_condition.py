"""常用策略条件原位编辑；不转换未知或旧版字段。"""
import copy
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QLineEdit, QWidget
from strategy_validation import clean_condition
from .condition_dialog import KINDS, NUMERIC, GROUPS, CDM_CATEGORIES

EDITABLE={'kind','value','min','max','spellID','cooldownID','cdmCategory','target','radius','control'}

class InlineCondition(QWidget):
    def __init__(self,condition,commit,parent=None):
        super().__init__(parent); self.condition=copy.deepcopy(condition); self.commit=commit; self.controls={}
        form=QFormLayout(self); form.setContentsMargins(0,0,0,0)
        kind=condition.get('kind') if isinstance(condition,dict) else None
        if kind=='auraPresence':
            message=QLabel('历史兼容条件：原生视觉光环仅供观察，不参与策略求值或派发。原始配置保持不变。')
            message.setWordWrap(True); form.addRow(message); return
        if kind not in KINDS or set(condition)-EDITABLE:
            form.addRow(QLabel('旧版或未知条件只读保留，可在原工作台查看。')); return
        self.form=form; self.current_kind=kind; self._loading=True
        self.kind=QComboBox()
        for category,kinds in GROUPS.items():
            for item in kinds: self.kind.addItem(category+' · '+KINDS[item],item)
        self.kind.setCurrentIndex(self.kind.findData(kind)); form.addRow('条件类型',self.kind)
        self.value=self._choice(form,'value','状态',[('是 / 活动',True),('否 / 非活动',False)])
        self.minimum=self._line(form,'min','最小值','不限')
        self.maximum=self._line(form,'max','最大值','不限')
        self.radius=self._choice(form,'radius','范围',[(str(n)+' 码',n) for n in (5,10,20,25,30,35,40)])
        self.target=self._choice(form,'target','目标',[('敌对','enemy'),('友方','friendly'),('自身','self'),('无目标','none'),('中立','neutral')])
        self.control=self._choice(form,'control','失控类型',[('任意','any'),('昏迷','stun'),('恐惧','fear'),('迷惑','confuse')])
        self.identity=self._line(form,'spellID','旧式观察 SpellID','与派发技能分开')
        self.cooldown_id=self._line(form,'cooldownID','CDM 冷却 ID','精确 CDM 观察项 ID')
        self.cdm_category=self._choice(form,'cdmCategory','CDM 分类',CDM_CATEGORIES)
        for key,widget in (('value',self.value),('min',self.minimum),('max',self.maximum),('radius',self.radius),('target',self.target),('control',self.control),('spellID',self.identity),('cooldownID',self.cooldown_id),('cdmCategory',self.cdm_category)):
            source_key='min' if key=='min' else 'max' if key=='max' else key
            if isinstance(widget,QLineEdit):
                if condition.get(source_key) is not None: widget.setText(str(condition[source_key]))
            elif condition.get(source_key) is not None:
                index=widget.findData(condition[source_key]); widget.setCurrentIndex(index if index>=0 else -1)
        self.message=QLabel(''); self.message.setWordWrap(True); form.addRow(self.message)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._loading=False
        self._show_fields(kind)

    def _line(self,form,key,title,placeholder):
        control=QLineEdit(); control.setPlaceholderText(placeholder); control.editingFinished.connect(self.apply)
        self.controls[key]=control; form.addRow(title,control); return control

    def _show_fields(self,kind):
        numeric=kind in NUMERIC
        is_cdm=kind in ('cdmCooldown','cdmBuff')
        same_kind=kind==self.condition.get('kind')
        legacy_id=(kind in ('auraPresence','learned','succeeded') or
                   is_cdm and same_kind and self.condition.get('spellID') is not None)
        direct_id=is_cdm and (not same_kind or self.condition.get('cooldownID') is not None or self.condition.get('spellID') is None)
        visible={self.value:kind not in NUMERIC and kind!='targetType',self.minimum:numeric,self.maximum:numeric,
            self.radius:kind=='nearbyEnemies',self.target:kind=='targetType',
            self.control:kind=='lossOfControl',self.identity:legacy_id,
            self.cooldown_id:direct_id,self.cdm_category:direct_id}
        for widget,show in visible.items():
            widget.setVisible(show); label=self.form.labelForField(widget)
            if label: label.setVisible(show)

    def _kind_changed(self,index):
        kind=self.kind.currentData()
        if kind not in KINDS: return
        if not self._loading and kind!=self.current_kind:
            self.current_kind=kind
            self.minimum.clear(); self.maximum.clear(); self.identity.clear(); self.cooldown_id.clear(); self.cdm_category.setCurrentIndex(-1)
            for widget in (self.value,self.radius,self.target,self.control): widget.setCurrentIndex(-1)
            self.message.setText('已选择新条件类型；请设置该条件所需参数。')
        self._show_fields(kind)
    def _choice(self,form,key,title,options):
        control=QComboBox()
        for label,value in options: control.addItem(label,value)
        control.setCurrentIndex(-1); control.activated.connect(self.apply); self.controls[key]=control; form.addRow(title,control); return control
    def apply(self,*args):
        candidate=copy.deepcopy(self.condition) if self.current_kind==self.condition.get('kind') else {'kind':self.current_kind}
        try:
            candidate['kind']=self.current_kind
            for key,widget in self.controls.items():
                if widget.isHidden(): continue
                if isinstance(widget,QComboBox):
                    value=widget.currentData()
                    if value is None: raise ValueError('请选择'+key)
                    candidate[key]=value
                else:
                    value=widget.text().strip()
                    if not value: candidate.pop(key,None); continue
                    number=float(value)
                    if key=='spellID' and not number.is_integer(): raise ValueError('技能 ID 必须为整数')
                    candidate[key]=int(number) if number.is_integer() else number
            clean_condition(candidate)
            if candidate!=self.condition:
                self.condition=copy.deepcopy(candidate)
                self.commit(candidate)
                return
            self.message.setText('')
        except (ValueError,TypeError,OverflowError) as exc: self.message.setText(str(exc))
