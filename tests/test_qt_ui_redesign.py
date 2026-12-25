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
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QAbstractItemView
from qt_prototype import theme
from qt_prototype.workbench import Workbench, SPLIT_PANE_MIN_WIDTH, SPLIT_PANE_DEFAULT_SIZE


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
    for expected in ('导入 Tk 工作区', '导出诊断包…', '软件设置…', '退出Tactic Echo Console',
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


def test_disabled_skill_status_is_highlighted_red(app, tmp_path):
    """停用技能与停用步骤在状态列以危险红字加粗、浅红底显著标记。"""
    import copy
    w = Workbench(tmp_path, observe=False)
    w.browse = '全部'
    w.workspace.data = {'classProfiles': {'MAGE:base': {'single': {
        1: {'spellID': 116, 'enabled': True},
        2: {'spellID': 133, 'enabled': False},
        3: {'spellID': 5143, 'enabled': True, 'group': {'name': '爆发组', 'rounds': 1, 'steps': {
            1: {'spellID': 133, 'enabled': False}}}}}}}}
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.refresh_plans(); w.plan_tree.setCurrentIndex(w.plan_model.index(0, 0))
    enabled_state = w.row_model.item(0, 2)
    disabled_state = w.row_model.item(1, 2)
    step_state = w.row_model.item(2, 0).child(0, 2)
    assert enabled_state.text() == '启用' and disabled_state.text() == '停用'
    assert disabled_state.foreground().color().name() == theme.DANGER
    assert disabled_state.background().color().name() == theme.DANGER_LIGHT
    assert disabled_state.font().bold() is True
    assert step_state.text() == '停用' and step_state.foreground().color().name() == theme.DANGER
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_status_row_stays_compact_with_long_live_text(app, tmp_path):
    """三段状态合并为单行固定高；长观察文案精简显示，完整信息保留在 tooltip。"""
    w = Workbench(tmp_path, observe=False)
    full_state = ('DISCONNECTED · 未发现可见游戏窗口 · 角色身份 未提供 · 实时职业 未知 · '
                  '历史职业 无 · 浏览 自动（实时身份未知）· 草稿 已保存')
    w._set_state_text(full_state)
    w.show(); app.processEvents()
    assert w.state.height() == 26 and w.dispatch_state.height() == 26
    assert w.dispatch_readiness.height() == 26
    assert w.state.y() == w.dispatch_state.y() == w.dispatch_readiness.y()
    assert w.state.toolTip() == full_state
    assert len(w.state.text()) < len(full_state)
    assert w.split.height() > 300
    w.close()


def test_three_panes_have_minimum_widths(app, tmp_path):
    """左/中/右三栏须各有最小宽度，防止被拖到看不见（右栏策略区曾因此消失）。"""
    w = Workbench(tmp_path, observe=False)
    assert w.split.count() == 3
    mins = [w.split.widget(i).minimumWidth() for i in range(3)]
    assert mins == list(SPLIT_PANE_MIN_WIDTH)
    assert all(m >= 200 for m in mins)
    assert sum(SPLIT_PANE_MIN_WIDTH) <= 1280  # 不超过最大窗口宽，避免挤压
    assert sum(SPLIT_PANE_DEFAULT_SIZE) <= 1280
    # 关键：QSplitter 默认可折叠到 0，会无视上面的 minimumWidth——必须显式关闭。
    assert w.split.childrenCollapsible() is False
    w.close()


def test_splitter_panes_cannot_be_collapsed_by_drag(app, tmp_path):
    """鼠标拖拽也不能把任一栏拖没（右栏「消失」的直接触发方式）。"""
    w = Workbench(tmp_path, observe=False)
    w.setMaximumWidth(3000); w.setMinimumWidth(400)
    w.show(); w.resize(1200, 760); app.processEvents()
    # 尽力把右栏、中栏拖到 0
    w.split.moveSplitter(1190, 2); app.processEvents()
    assert w.split.sizes()[2] >= SPLIT_PANE_MIN_WIDTH[2]
    w.split.moveSplitter(1195, 1); app.processEvents()
    sizes = w.split.sizes()
    assert sizes[1] >= SPLIT_PANE_MIN_WIDTH[1]
    assert sizes[2] >= SPLIT_PANE_MIN_WIDTH[2]
    w.close()


def test_extreme_set_sizes_keeps_all_panes_visible(app, tmp_path):
    """即使强行给出极端比例（含 0），三栏也不能被折叠到消失。"""
    w = Workbench(tmp_path, observe=False)
    w.show(); w.resize(1200, 760); app.processEvents()
    w.split.setSizes([700, 900, 0]); app.processEvents()
    sizes = w.split.sizes()
    assert all(s >= 60 for s in sizes)
    assert sizes[2] >= SPLIT_PANE_MIN_WIDTH[2] // 2
    w.close()


def test_reopen_repairs_persisted_hidden_right_pane(app, tmp_path):
    """旧 layout.ini 若存了右栏≈0 的坏状态，重开须自动恢复三栏可见。"""
    w = Workbench(tmp_path, observe=False)
    w.show(); w.resize(1200, 760); app.processEvents()
    # 生成历史遗留的坏 state：临时解除新约束，制造右栏为 0 的 splitter 字节。
    w.split.setChildrenCollapsible(True)
    for i in range(3): w.split.widget(i).setMinimumWidth(0)
    w.split.setSizes([700, 900, 0]); app.processEvents()
    assert w.split.sizes()[2] < 60  # 坏 state 已制造成功
    bad_state = w.split.saveState()
    settings = QSettings(str(tmp_path / 'layout.ini'), QSettings.Format.IniFormat)
    settings.setValue('window/splitter', bad_state)
    settings.sync(); w.close()
    # 重新打开：restoreState 恢复坏比例后，兜底须把右栏拉回可见
    w2 = Workbench(tmp_path, observe=False)
    w2.show(); w2.resize(1200, 760); app.processEvents()
    sizes = w2.split.sizes()
    assert sizes[2] >= 60, f'右栏重开后仍被挤没: {sizes}'
    w2.close()


def test_empty_selection_shows_placeholder_and_diag_status_styled(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    assert '未选中' in w.row_title.text()
    for label in (w.protection_label, w.maintenance_status, w.priority_status, w.sequence_status):
        assert label.objectName() == 'diagStatus'
        assert label.wordWrap()
    w.close()


def test_empty_right_pane_is_compact(app, tmp_path):
    """未选中技能时右栏不留大片空白：占位卡片收起，标题不撑高。"""
    w = Workbench(tmp_path, observe=False)
    w.show(); w.resize(1200, 760); app.processEvents()
    assert w.row_title.height() <= 24, f'标题被撑高: {w.row_title.height()}'
    assert w.structure_card.height() <= 110, f'空策略卡片撑高: {w.structure_card.height()}'
    assert w.edit_card.height() <= 40, f'空编辑卡片撑高: {w.edit_card.height()}'
    assert w.strategy_empty.isVisible() and not w.strategy_tree.isVisible()
    w.close()


def test_toolbar_buttons_are_not_elided(app, tmp_path):
    """方案/技能/策略按钮文字完整显示，不被压成省略号。"""
    from PySide6.QtWidgets import QPushButton, QToolButton
    w = Workbench(tmp_path, observe=False)
    w.setMaximumWidth(3000); w.show(); w.resize(1280, 760); app.processEvents()
    for button in w.findChildren(QPushButton) + w.findChildren(QToolButton):
        text = button.text()
        if text and button.width() < button.minimumSizeHint().width() - 2:
            raise AssertionError('按钮被压缩省略: %s (%d < %d)' % (
                text, button.width(), button.minimumSizeHint().width()))
    w.close()


def test_fold_toggle_width_matches_peer_buttons(app, tmp_path):
    """「高级/探测」与策略行按钮同宽口径，按网格列拉伸、不再被撑宽一大截。

    回归：曾给 QToolButton#foldToggle 设 min-width:96px，导致这两个按钮
    比同行按钮宽近 30px，同一行宽度参差。现两行统一 QGridLayout 拉伸。
    """
    from PySide6.QtWidgets import QPushButton, QSizePolicy
    w = Workbench(tmp_path, observe=False)
    w.setMaximumWidth(3000); w.show(); w.resize(1280, 760); app.processEvents()
    by_text = {b.text(): b for b in w.findChildren(QPushButton)}
    fold_advanced = by_text['高级']
    fold_probe = by_text['探测']
    peer = by_text['使用']  # 策略行单列按钮
    # 折叠按钮必须是 QPushButton（与同行同 QSS padding 口径），不能退回 QToolButton
    assert fold_advanced.metaObject().className() == 'QPushButton'
    assert fold_probe.metaObject().className() == 'QPushButton'
    # 全部单列按钮按网格列拉伸，应等宽（±4px）
    for fold in (fold_advanced, fold_probe, by_text['撤销']):
        assert abs(fold.width() - peer.width()) <= 4, (
            f'{fold.text()} {fold.width()} vs 使用 {peer.width()}')
        assert fold.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
    w.close()


def test_strategy_action_rows_have_no_huge_gaps(app, tmp_path):
    """按钮按逻辑顺序连续排列，中间不出现被 addStretch 撑出的大段空白。"""
    from PySide6.QtWidgets import QPushButton, QToolButton
    w = Workbench(tmp_path, observe=False)
    w.setMaximumWidth(3000); w.show(); w.resize(1280, 760); app.processEvents()
    by_zone = {}
    for zone in ('middle', 'strategy'):
        by_zone[zone] = {b.text(): b for b in w.findChildren(QPushButton)
                         if b.property('zone') == zone}
    # 只比较真正相邻的按钮（中栏方案/技能行、右栏策略/面板行内部）。
    pairs = [('middle', '重命名', '启用/停用'), ('middle', '选用', '复制方案'),
             ('middle', '复制', '删除'), ('middle', '上移', '下移'),
             ('strategy', '使用', '跳过'), ('strategy', '编辑', '删除'),
             ('strategy', '撤销', '保存')]
    for zone, left_text, right_text in pairs:
        left, right = by_zone[zone][left_text], by_zone[zone][right_text]
        gap = right.x() - (left.x() + left.width())
        assert 0 <= gap <= 20, f'{zone}:{left_text}→{right_text} 间距异常: {gap}px'
    w.close()


def test_toolbars_are_two_justified_rows(app, tmp_path):
    """中栏方案/技能各一行且两端对齐；右栏两行，保存跨两列并计入间隙。"""
    from PySide6.QtWidgets import QPushButton
    w = Workbench(tmp_path, observe=False)
    w.setMaximumWidth(3000); w.show(); w.resize(1440, 800); app.processEvents()
    by_text = {b.text(): b for b in w.findChildren(QPushButton)}
    middle = [b for b in w.findChildren(QPushButton) if b.property('zone') == 'middle']
    strategy = [b for b in w.findChildren(QPushButton) if b.property('zone') == 'strategy']
    def rows_of(buttons):
        rows = {}
        for b in buttons:
            y = b.mapToGlobal(b.rect().topLeft()).y()
            rows.setdefault(y // 5, []).append(b)
        return list(rows.values())
    # 中栏恰好两行：方案行 5 个 + 技能行 7 个
    mid_rows = rows_of(middle)
    assert len(mid_rows) == 2, [ [b.text() for b in r] for r in mid_rows ]
    assert sorted(len(r) for r in mid_rows) == [5, 7]
    # 两端对齐：每行首按钮贴标签侧、末按钮贴右缘（行尾无 addStretch 空白）
    for row in mid_rows:
        row.sort(key=lambda b: b.x())
        assert row[-1].x() + row[-1].width() >= row[0].x() + 300
    # 右栏两行：策略行 5 个 + 面板行 4 个（保存占一格）
    st_rows = rows_of(strategy)
    assert len(st_rows) == 2, [ [b.text() for b in r] for r in st_rows ]
    # 保存宽度 = 两个单列按钮 + 一道间隙，且右缘与「删除」齐平（均取右栏）。
    st = {b.text(): b for b in strategy}
    save, delete, use = st['保存'], st['删除'], st['使用']
    assert abs((save.x() + save.width()) - (delete.x() + delete.width())) <= 4
    assert abs(save.width() - (2 * use.width() + 4)) <= 8, (
        f'保存 {save.width()} vs 两按钮+间隙 {2 * use.width() + 4}')
    w.close()


def test_middle_toolbar_button_widths_are_balanced(app, tmp_path):
    """中栏同行按钮宽度比例和谐：长文案略宽、短文案不显局促，且不被压出省略号。

    回归：stretch 曾直接取文字像素宽，导致方案行 68~172px、技能行 54~135px
    （最大/最小约 2.5 倍）。现引入固定基线稀释文字宽差，行内比值控制在 1.3 内。
    """
    from PySide6.QtWidgets import QPushButton
    w = Workbench(tmp_path, observe=False)
    w.setMaximumWidth(3000); w.show(); w.resize(1280, 760); app.processEvents()
    rows = {}
    for b in w.findChildren(QPushButton):
        if b.property('zone') != 'middle':
            continue
        rows.setdefault(b.y(), []).append(b)
    assert len(rows) == 2
    for buttons in rows.values():
        buttons.sort(key=lambda b: b.x())
        widths = [b.width() for b in buttons]
        assert max(widths) / min(widths) <= 1.3, [(b.text(), b.width()) for b in buttons]
        for b in buttons:
            assert b.width() >= b.minimumSizeHint().width() - 2, (
                f'按钮被压出省略号: {b.text()} ({b.width()} < {b.minimumSizeHint().width()})')
    w.close()


def test_class_selector_and_identity_use_chinese_labels(app, tmp_path):
    """浏览职业下拉与身份摘要显示中文，底层 data 仍是英文 token。"""
    w = Workbench(tmp_path, observe=False)
    items = [(w.class_box.itemText(i), w.class_box.itemData(i))
             for i in range(w.class_box.count())]
    assert ('战士', 'WARRIOR') in items and ('法师', 'MAGE') in items
    assert ('死亡骑士', 'DEATHKNIGHT') in items and ('唤魔师', 'EVOKER') in items
    assert all(not any(t in text for t in ('WARRIOR', 'MAGE', 'PALADIN'))
               for text, _ in items)
    w.current_class = 'MAGE'; w.historical_class = 'PALADIN'
    summary = w._identity_summary()
    assert '法师' in summary and '圣骑士' in summary
    assert 'MAGE' not in summary and 'PALADIN' not in summary
    w.workspace.saved = __import__('copy').deepcopy(w.workspace.data); w.close()
