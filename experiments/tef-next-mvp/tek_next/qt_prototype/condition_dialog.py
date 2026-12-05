"""按已有模型编辑条件，未知条件只读并由原数据保留。"""
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QMessageBox, QLabel, QCompleter
from PySide6.QtCore import Qt
from strategy_validation import clean_condition

KINDS={'usable':'技能可用性','range':'技能范围','distance':'目标距离','moving':'移动状态','enemies':'可见敌人数','nearbyEnemies':'范围内敌人数','cdmCooldown':'CDM 冷却','cdmBuff':'CDM 增益','cooldown':'技能冷却','combat':'战斗状态','targetType':'目标类型','learned':'已学技能','succeeded':'成功记录','lossOfControl':'自身失控','comboPoints':'连击点','arcaneBlastStacks':'奥冲层数'}
NUMERIC={'distance','enemies','nearbyEnemies','comboPoints','arcaneBlastStacks'}
GROUPS={
    '技能状态':('usable','range','cooldown','learned','succeeded'),
    '自身状态':('moving','combat','lossOfControl'),
    '目标与环境':('distance','targetType','enemies','nearbyEnemies'),
    '光环与 CDM':('cdmCooldown','cdmBuff'),
    '职业专属':('comboPoints','arcaneBlastStacks'),
}
DESCRIPTIONS={
    'usable':'按公开技能状态判断可用性；未知状态不会按可用处理。',
    'range':'读取技能公开的范围状态。',
    'distance':'按目标距离区间判断，可填写最小值和最大值。',
    'moving':'判断玩家当前是否移动。',
    'enemies':'按可见敌人数范围判断。',
    'nearbyEnemies':'按指定码数内可见敌人数范围判断。',
    'cdmCooldown':'读取指定 CDM 技能的冷却活动状态。',
    'cdmBuff':'读取指定 CDM 增益是否存在。',
    'cooldown':'判断当前技能是否处于冷却中。',
    'combat':'判断玩家是否处于战斗中。',
    'targetType':'按当前目标公开类型判断。',
    'learned':'判断指定技能是否已学习。',
    'succeeded':'判断指定技能是否有成功记录。',
    'lossOfControl':'判断玩家是否处于昏迷、恐惧或迷惑等失控状态。',
    'comboPoints':'按连击点数区间判断。',
    'arcaneBlastStacks':'按奥术冲击层数区间判断。',
}

class ConditionDialog(QDialog):
    def __init__(self,parent,condition=None):
        super().__init__(parent); self.setWindowTitle('策略条件'); self.original=condition; self.result_condition=None
        form=QFormLayout(self); self.kind=QComboBox(); self.kind.addItem('搜索或选择条件…',None); self.kind.setEditable(True); self.kind.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for category,kinds in GROUPS.items():
            for key in kinds:
                self.kind.addItem(category+' · '+KINDS[key],key)
                index=self.kind.count()-1; self.kind.setItemData(index,DESCRIPTIONS[key],Qt.ItemDataRole.ToolTipRole)
        completer=QCompleter([self.kind.itemText(i) for i in range(1,self.kind.count())],self); completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); completer.setFilterMode(Qt.MatchFlag.MatchContains); self.kind.setCompleter(completer)
        self.description=QLabel('条件按类别整理；输入名称可搜索。未知条件会原样保留，但不能在此新建。'); self.description.setWordWrap(True)
        self.value=QComboBox(); self.value.addItem('是 / 活动',True); self.value.addItem('否 / 非活动',False)
        self.minimum=QLineEdit(); self.maximum=QLineEdit(); self.radius=QComboBox()
        for n in (5,10,20,25,30,35,40): self.radius.addItem(str(n)+' 码',n)
        self.identity=QLineEdit(); self.identity.setPlaceholderText('留空使用当前技能')
        self.target=QComboBox()
        for text,value in (('敌对','enemy'),('友方','friendly'),('自身','self'),('无目标','none'),('中立','neutral')): self.target.addItem(text,value)
        self.control=QComboBox()
        for text,value in (('任意','any'),('昏迷','stun'),('恐惧','fear'),('迷惑','confuse')): self.control.addItem(text,value)
        for name,widget in (('条件类型',self.kind),('说明',self.description),('状态',self.value),('最小值',self.minimum),('最大值',self.maximum),('范围',self.radius),('观察技能 ID',self.identity),('目标类型',self.target),('失控类型',self.control)): form.addRow(name,widget)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(self.accept_checked); buttons.rejected.connect(self.reject); form.addRow(buttons)
        self.kind.currentIndexChanged.connect(self.update_fields)
        if condition and condition.get('kind') in KINDS:
            self.kind.setCurrentIndex(self.kind.findData(condition['kind'])); self.kind.setEnabled(False)
            for key,widget in (('min',self.minimum),('max',self.maximum),('spellID',self.identity)):
                if condition.get(key) is not None: widget.setText(str(condition[key]))
            for key,widget in (('value',self.value),('target',self.target),('control',self.control),('radius',self.radius)):
                if condition.get(key) is not None:
                    i=widget.findData(condition[key]); widget.setCurrentIndex(i if i>=0 else -1)
        self.update_fields()
    def update_fields(self):
        kind=self.kind.currentData(); form=self.layout()
        self.description.setText(DESCRIPTIONS.get(kind,'请选择一个条件类型。') if kind is not None else '条件按类别整理；输入名称可搜索。未知条件会原样保留，但不能在此新建。')
        for widget,visible in ((self.value,kind is not None and kind not in NUMERIC and kind!='targetType'),(self.minimum,kind in NUMERIC),(self.maximum,kind in NUMERIC),(self.radius,kind=='nearbyEnemies'),(self.identity,kind in ('cdmCooldown','cdmBuff','learned','succeeded')),(self.target,kind=='targetType'),(self.control,kind=='lossOfControl')):
            widget.setVisible(visible); form.labelForField(widget).setVisible(visible)
    def accept_checked(self):
        kind=self.kind.currentData()
        if kind is None: QMessageBox.warning(self,'条件无效','请选择条件类型。'); return
        try:
            result={'kind':kind}
            if kind in NUMERIC:
                for key,field in (('min',self.minimum),('max',self.maximum)):
                    if field.text().strip():
                        n=float(field.text()); result[key]=int(n) if n.is_integer() else n
                if kind=='nearbyEnemies': result['radius']=self.radius.currentData()
            elif kind=='targetType': result['target']=self.target.currentData()
            else:
                result['value']=self.value.currentData()
                if kind=='lossOfControl': result['control']=self.control.currentData()
            if kind in ('cdmCooldown','cdmBuff','learned','succeeded') and self.identity.text().strip(): result['spellID']=int(self.identity.text())
            clean_condition(result)
            if self.original:
                extra=set(self.original)-set(result)-{'value','min','max','spellID','target','radius','control'}
                if extra: raise ValueError('条件包含旧版或未知字段，请在原工作台编辑。')
            self.result_condition=result; self.accept()
        except (ValueError,TypeError) as exc: QMessageBox.warning(self,'条件无效',str(exc))
