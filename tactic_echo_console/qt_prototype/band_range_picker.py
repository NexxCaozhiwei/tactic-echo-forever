"""HP／MP／连击点等档位条件的连续多选区间控件（未选白色、选中高亮）。

点击未选档位可扩展为连续区间（点两端选中间）；点击已选端点缩一段，
点击区间内部段则以该段重选；点击唯一选中段清空。选择结果写回
min/max 文本字段，沿用原有校验、保存和求值链路，不新增配置字段。
"""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from band_selection import band_label, bounds_from_selection, next_selection, selection_from_bounds

BAND_STYLE = (
    'QToolButton#bandSegment { background: #ffffff; border: 1px solid #c8d1dd; '
    'border-radius: 4px; min-height: 22px; font-size: 8pt; padding: 2px 4px; }'
    'QToolButton#bandSegment:hover { border-color: #3578ca; background: #e9f1fe; }'
    'QToolButton#bandSegment:checked { background: #3578ca; border-color: #245aab; '
    'color: #ffffff; font-weight: 700; }'
    'QToolButton#bandSegment:focus { border-color: #245aab; }'
)


class BandRangePicker(QWidget):
    selection_changed = Signal(object, object)

    def __init__(self, count=5, parent=None):
        super().__init__(parent)
        self.setObjectName('bandRangePicker')
        self.setStyleSheet(BAND_STYLE)
        self.count = 5
        self.buttons = []
        self._syncing = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(2)
        self.caption = QLabel('')
        self.caption.setObjectName('fieldLabel')
        root.addWidget(self.caption)
        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        root.addLayout(self.grid)
        self.rebuild(count)

    def rebuild(self, count):
        if count not in (5, 6, 10):
            count = 5
        self.count = count
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.buttons = []
        columns = 6 if count == 6 else 5
        for index in range(count):
            button = QToolButton()
            button.setObjectName('bandSegment')
            button.setCheckable(True)
            button.setText(band_label(index, count))
            button.setToolTip('点选档位形成连续区间；选中高亮，未选为默认白色。')
            button.clicked.connect(lambda checked, i=index: self._on_clicked(i, checked))
            self.grid.addWidget(button, index // columns, index % columns)
            self.buttons.append(button)
        self._update_caption()

    def selected(self):
        return [index for index, button in enumerate(self.buttons) if button.isChecked()]

    def set_selection(self, indices, emit=False):
        self._syncing = True
        try:
            selected = set(indices or [])
            for index, button in enumerate(self.buttons):
                button.setChecked(index in selected)
            self._update_caption()
        finally:
            self._syncing = False
        if emit:
            self.selection_changed.emit(*bounds_from_selection(sorted(selected), self.count))

    def set_bounds(self, minimum, maximum):
        self.set_selection(selection_from_bounds(minimum, maximum, self.count))

    def _update_caption(self):
        selected = self.selected()
        if not selected:
            self.caption.setText('未选档位；点选连续区间或填写下方数值')
            return
        bounds = bounds_from_selection(selected, self.count)
        if bounds is None:
            self.caption.setText('区间不连续')
            return
        if self.count == 6:
            self.caption.setText('已选连击点 %d～%d（点两端选中间，再点端点缩回）' % bounds)
        else:
            self.caption.setText('已选 %d–%d%%（点两端选中间，再点端点缩回）' % bounds)

    def _on_clicked(self, index, checked):
        if self._syncing:
            return
        # QAbstractButton 在发出 clicked(checked) 前已经翻转了按钮状态；
        # selected() 是点击后的结果，先还原点击前的选择再交给纯逻辑计算。
        after = self.selected()
        before = [i for i in after if i != index] if checked else sorted(after + [index])
        new_selection = next_selection(before, index, checked, self.count)
        if new_selection is None:
            self.set_selection(after, emit=False)
            return
        self.set_selection(new_selection, emit=True)
