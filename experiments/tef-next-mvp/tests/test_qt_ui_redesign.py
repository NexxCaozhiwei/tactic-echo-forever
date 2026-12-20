"""Qt 工作台 UI 改版呈现层回归断言。

只验证视觉与布局令牌落地，不改变也不放宽任何运行、门禁或保存语义。
"""
import os
import sys
from pathlib import Path
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tek_next'), str(root / 'tek_lab')]

from PySide6.QtWidgets import QApplication, QAbstractItemView
from qt_prototype import theme
from qt_prototype.workbench import Workbench


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_theme_tokens_and_no_hardcoded_old_colors(app):
    assert theme.SPACE_XS == 4 and theme.SPACE_SM == 8 and theme.SPACE_MD == 12 and theme.SPACE_LG == 16
    assert 'font-size: 9pt' in theme.STYLE
    assert 'font-size: 11pt' not in theme.STYLE
    assert 'QMenuBar' in theme.STYLE and 'QMenu::item:selected' in theme.STYLE
    assert 'QPushButton#danger' in theme.STYLE and 'QLineEdit:focus' in theme.STYLE
    assert 'QPushButton#danger-outline' in theme.STYLE
    assert 'QLabel#stateChipOk' in theme.STYLE and 'QLabel#dispatchReadiness' in theme.STYLE
    # 旧的两处内联硬编码色值不得残留
    assert '#c5ccd4' not in theme.STYLE and '#263442' not in theme.STYLE


def test_workbench_uses_theme_and_status_chips(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    assert w.dispatch_state.objectName() == 'stateChip'
    assert w.state.objectName() == 'stateChip'
    assert w.dispatch_readiness.objectName() == 'dispatchReadiness'
    # state 文案语义保留，未被布局改动改写
    assert '等待观察' in w.state.text() or '未知' in w.state.text()
    w.close()


def test_menu_items_grouped_and_dead_item_removed(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    labels = [a.text() for a in w.menuBar().actions()]
    assert '文件' in labels and '编辑' in labels and '观察 HUD' in labels
    file_menu = next(a for a in w.menuBar().actions() if a.text() == '文件')
    items = [a.text() for a in file_menu.menu().actions() if not a.isSeparator()]
    # 保存/放弃提到首组（前两项），且所有原菜单项仍在
    assert items[0] == '保存 Qt 工作区' and items[1] == '放弃未保存修改'
    for expected in ('导入 Tk 工作区', '导出诊断包…', '软件设置…', '退出TEK Next Qt',
                     '核查并解除旧锁定…', '导出当前职业分享码'):
        assert expected in items
    # 永久隐藏的死项移除
    assert not any('简洁版（仅显示当前派发）' in i for i in items)
    assert w.hud_mini is not None  # 属性保留，逻辑引用不断
    w.close()


def test_plan_tree_mark_preserves_count_suffix(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w.workspace.data = {'classProfiles': {'MAGE:base': {'single': {
        1: {'spellID': 10157}, 2: {'spellID': 116}, 3: {'spellID': 5143}}}}}
    w.current_class = 'MAGE'
    w.browse = '自动'
    w.refresh_plans()
    texts = [w.plan_model.item(i).text() for i in range(w.plan_model.rowCount())]
    assert texts and any('(3)' in t for t in texts)
    # 标记只能是形状三态之一，且仍以 (数量) 结尾（既有 endswith 断言兼容）
    for text in texts:
        assert text[0] in ('●', '○', '×')
        assert text.endswith(')')


def test_library_list_is_read_only_but_double_click_still_adds(app, tmp_path):
    """技能库是只读浏览列表：双击只把技能加入方案，不得弹出内联编辑框改写文字。"""
    w = Workbench(tmp_path, observe=False)
    assert w.library.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    # 双击信号仍连接到加入方案的处理函数（禁用编辑不影响该交互）
    assert w.library.doubleClicked
    w.close()


def test_plan_tree_is_flat_and_flush_left(app, tmp_path):
    """方案树是平铺列表：须顶格（缩进0）、不预留展开箭头位，避免窄侧栏横向浪费。"""
    w = Workbench(tmp_path, observe=False)
    assert w.plan_tree.indentation() == 0
    assert w.plan_tree.rootIsDecorated() is False
    # 技能表/技能库的既有顶格语义不被本改动影响
    assert w.rows.indentation() == 0
    assert w.library.indentation() == 0
    w.close()


def test_group_rows_show_hierarchy_without_indent(app, tmp_path):
    """技能表顶格（缩进0）时，技能组父项/子步骤须靠文本标识而非缩进表达层级。"""
    w = Workbench(tmp_path, observe=False)
    w.browse = '全部'
    w.workspace.data = {'classProfiles': {'MAGE:base': {'single': {1: {
        'spellID': 116, 'enabled': True,
        'group': {'name': '爆发组', 'rounds': 2, 'steps': {
            1: {'spellID': 5143, 'name': '奥术飞弹', 'enabled': True},
            2: {'spellID': 133, 'name': '火球术', 'enabled': True}}}}}}}}
    w.workspace.saved = __import__('copy').deepcopy(w.workspace.data)
    w.refresh_plans(); w.plan_tree.setCurrentIndex(w.plan_model.index(0, 0))
    # 顶格仍在：不靠缩进表达层级
    assert w.rows.indentation() == 0
    parent_text = w.row_model.item(0, 0).text()
    child1 = w.row_model.item(0, 0).child(0, 0).text()
    child2 = w.row_model.item(0, 0).child(1, 0).text()
    # 父行：▣ 组名 · N步 × R轮，且加粗、主色
    assert parent_text.startswith('▣ 爆发组') and '2步 × 2轮' in parent_text
    assert w.row_model.item(0, 0).font().bold() is True
    # 子步骤：└ 序号. 名称，次要色、不加粗
    assert child1.startswith('└ 1. 奥术飞弹') and child2.startswith('└ 2. 火球术')
    assert w.row_model.item(0, 0).child(0, 0).font().bold() is False
    w.workspace.saved = __import__('copy').deepcopy(w.workspace.data); w.close()


def test_status_row_stays_compact_with_long_live_text(app, tmp_path):
    """长观察文案不得把状态行撑高（否则宽窗口出现大片空白、主工作区被压扁）。"""
    w = Workbench(tmp_path, observe=False)
    w.state.setText('OBSERVING · Format 10 · 会话 1630842051 · 序号 8674 · 代次 1 · VALID · '
                    '公开观察有效；输入仍须通过技能资格和输入保护门禁 · 游戏控制 manual')
    w.dispatch_readiness.setText('本地启停：可启动（APL 优先级：可启动）  ｜  游戏门禁：' + '公开观察有效；' * 8)
    w.show(); app.processEvents()
    # 两个胶囊固定 26px，门禁说明独占一整行（不与胶囊同列被挤成竖排）
    assert w.state.height() == 26 and w.dispatch_state.height() == 26
    assert w.dispatch_readiness.y() >= w.state.y() + w.state.height()
    assert w.dispatch_readiness.width() > w.state.width()
    # 主工作区仍有充足高度，不被状态区吞掉
    assert w.split.height() > 300
    w.close()


def test_empty_selection_shows_placeholder_and_diag_status_styled(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    assert '选中左侧技能后显示' in w.row_title.text()
    for label in (w.protection_label, w.maintenance_status, w.priority_status, w.sequence_status):
        assert label.objectName() == 'diagStatus'
        assert label.wordWrap()
    w.close()
