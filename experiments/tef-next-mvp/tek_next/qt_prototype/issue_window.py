"""集中问题列表和有限诊断详情；归档与输入记录完全独立。"""
import json
from issue_collector import CATEGORY_NAMES,SEVERITY_NAMES
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QTableWidget,QTableWidgetItem,QPlainTextEdit,QLabel,QCheckBox,QMessageBox

class IssueWindow(QDialog):
    def __init__(self,collector,export,parent=None,review=None):
        super().__init__(parent);self.collector=collector;self.setWindowTitle('集中问题与Codex诊断');self.resize(1000,650)
        layout=QVBoxLayout(self)
        self.summary=QLabel();self.summary.setWordWrap(True);layout.addWidget(self.summary)
        bar=QHBoxLayout();self.show_archived=QCheckBox('显示已归档');self.show_archived.toggled.connect(self.refresh);bar.addWidget(self.show_archived)
        for title,callback in [('刷新',self.refresh),('归档选中诊断',self.archive),('导出Codex诊断包',export)]:
            b=QPushButton(title);b.clicked.connect(callback);bar.addWidget(b)
        if review:
            button=QPushButton("核查未确认输入");button.clicked.connect(review);bar.addWidget(button)
        layout.addLayout(bar)
        self.table=QTableWidget(0,7);self.table.setHorizontalHeaderLabels(['分类','等级','技能ID','次数','最近出现','状态','原因'])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self.details);layout.addWidget(self.table,1)
        self.detail=QPlainTextEdit();self.detail.setReadOnly(True);layout.addWidget(self.detail,1);self.refresh()
    def refresh(self,*args):
        snapshot=self.collector.snapshot();self.rows=[i for i in snapshot['issues'] if self.show_archived.isChecked() or not i['archived']]
        count,total=self.collector.counts()
        capacity=snapshot.get('capacity') or {}
        notice=''
        if capacity.get('rolled_out'):notice+=f"已达收集容量上限，{capacity['rolled_out']} 类最旧问题已滚动归档，列表只显示在线条目。"
        if capacity.get('trimmed_events'):notice+=f"已按最旧顺序裁剪 {capacity['trimmed_events']} 条事件身份用于去重。"
        if capacity.get('archive_error'):notice+=str(capacity['archive_error'])
        self.summary.setText(f'未归档警告／错误 {count} 类，累计 {total} 次；普通游戏失败及确认未发送为信息记录。归档不解除未确认输入。'+str(snapshot.get('storage_error') or '')+notice)
        self.table.setRowCount(len(self.rows))
        for index,item in enumerate(self.rows):
            values=[CATEGORY_NAMES.get(item['category'],item['category']),SEVERITY_NAMES.get(item['severity'],item['severity']),item.get('spellID'),item['occurrence_count'],item['last_seen'],
                    '已归档' if item['archived'] else '关联输入已结清' if item['resolved'] else '待分析',item['reason']]
            for col,value in enumerate(values):self.table.setItem(index,col,QTableWidgetItem(str(value if value is not None else '未知')))
        self.table.resizeColumnsToContents();self.table.setColumnWidth(6,320)
        if self.rows:self.table.selectRow(0)
        else:self.detail.clear()
    def details(self):
        row=self.table.currentRow()
        if 0<=row<len(self.rows):self.detail.setPlainText(json.dumps(self.rows[row],ensure_ascii=False,indent=2))
    def archive(self):
        row=self.table.currentRow()
        if 0<=row<len(self.rows):
            if not self.collector.archive(self.rows[row]['issue_id']):QMessageBox.warning(self,'归档失败','问题库无法写入；输入记录未修改。')
            self.refresh()
