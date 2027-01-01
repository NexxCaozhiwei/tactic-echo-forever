"""Qt 工作台迁移候选：配置草稿及公开 Format 10 观察。"""
import copy
import json
import math
import queue
import time
import uuid
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QSortFilterProxyModel, QSettings, QUrl
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QFont, QFontMetrics, QKeySequence, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFormLayout,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSpinBox, QSplitter, QDialog, QDialogButtonBox,
    QTreeView, QVBoxLayout, QWidget, QDoubleSpinBox, QInputDialog, QPlainTextEdit, QDockWidget, QScrollArea, QToolButton, QProgressDialog, QFileDialog, QFrame, QSizePolicy)
from bridge import Observer, key_label, library as plan_library
from spell_name_catalog import get_catalog as get_spell_name_catalog
from plan_model import set_fields, set_behavior, set_internal_cd, replace_group, replace_strategies, sequence
from .condition_dialog import ConditionDialog, KINDS
from .hud import ObservationHud
from .drag_tree import DragTree
from .inline_condition import InlineCondition
from .assets import AssetService
from .performance import RuntimePerformance
from workspace_context import CLASSES, CLASS_LABELS, class_label, class_plans, public_class
from .theme import STYLE, SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG, PRIMARY_DARK, TEXT_SUB, TEXT_MUTED, DANGER, DANGER_LIGHT
from .workspace import Workspace
from .app_settings import AppSettingsStore
from .software_settings import SoftwareSettingsDialog
from .diagnostics_bundle import cleanup_old_logs, expired_log_paths, export_diagnostic_bundle, runtime_diagnostic_snapshot
from .project_transfer import ProjectTransferActions
from input_protection import InputProtection
from tek_io.physical_input import SemiAutoTrigger
from dispatch_readiness import (ReadinessContext, dispatch_start_readiness, dispatch_game_gate,
                                DISPATCH_MODES, MODE_LABELS, dispatch_mode_gate, dispatch_mode_auto_action)
from maintenance_dispatch import SingleAttempt, attempt_once, configured_maintenance, public_cast_identity
from preemption_controller import PreemptionController, FOLLOWUP_WINDOW
from cast_tail_controller import CastTailController
from cast_history import CastHistory
from maintenance_lease import MaintenanceLease
from maintenance_journal import PendingJournal
from receipt_matcher import Attempt as ReceiptAttempt, ReceiptMatcher, interpret_observation
from dispatch_records import (persist_before_input_call, persist_input_outcome,
                              persist_receipt_state, persist_receipt_resolution,
                              settle_not_called_attempt)
from diagnostics import SessionLog
from issue_collector import (IssueCollector,IssueLog,classify_observation_state,
    normalize_observation_reason,observation_ingestable,OBS_PERSISTENT_SECONDS)
from strategy_preview import preview_row, configured_cdm_page, plan_bar_rank_preview
from priority_preview import (preview_priority, reset_combat_usage_on_entry,
                              reconcile_group_consumed_target, record_finished_group_previews,
                              observe_priority_edges)
from maintenance_diagnostics import trace_maintenance
from list_loop import ListLoopRun
from trigger_policy import TriggerPolicyState
from condition_capabilities import (CONDITION_CAPABILITIES, MAINTENANCE_SUPPORTED_CLASSES,
                                    is_mode_value_supported)

DISPATCH_SUCCESS_REEVALUATION_SECONDS = 0.05
DISPATCH_FAILURE_RETRY_SECONDS = 0.15
DISPATCH_NO_START_TIMEOUT_SECONDS = 0.75

# 三栏工作区最小宽度：左=方案/技能库，中=技能表与按钮，右=策略条件与编辑。
# 依各栏内容容量设定；中栏最宽（技能表 4 列 + 分组按钮行）。按钮拆行后，
# 单行按钮自然宽度之和约 410px，故中栏最小 440 即不产生省略号。
SPLIT_PANE_MIN_WIDTH = (200, 440, 300)
SPLIT_PANE_DEFAULT_SIZE = (240, 560, 340)

def _metric_text(value):
    return '未知' if type(value) not in (int,float) else f'{value:.3f}'

def _receipt_basis_text(receipt):
    if isinstance(receipt,dict) and receipt.get('basis')=='PUBLIC_FAILED_TERMINAL_WITHOUT_START':
        return '同技能公开失败终态（未观察到起手）'
    return '匹配的起手与终态 castGUID'

class Workbench(ProjectTransferActions,QMainWindow):
    def __init__(self,root,observe=True):
        super().__init__(); self._exit_requested=False;self.tray_controller=None
        from .application_icon import application_icon
        self.setWindowIcon(application_icon())
        self.root=Path(root); self.workspace=Workspace(self.root/'workspace.json')
        self.issue_collector=IssueCollector(self.root/'issues'/'issues-v1.json')
        self.app_settings_store=AppSettingsStore(self.root/'app-settings.json'); self.app_settings=self.app_settings_store.load()
        self.current_class=None; self.historical_class=None; self.browse='自动'; self.plans=[]; self.selected=None; self.actions=[]; self.action_signature=None; self.history=[]; self.future=[]; self.latest_fields=None
        # 本机运行模式（游戏端门禁已旁路）：auto/semi/manual/stop 全部由 QT 决定何时编排。
        self.dispatch_mode='auto'; self.dispatch_semi_key=None
        self.auto_paused=False; self.auto_last_combat=None
        # HUD 左键本地开门轮次与右键单发：纯本地语义，不写游戏端门禁。
        self.hud_gate_round=None; self.hud_single_shot=False; self.hud_gate_standby=False
        # HUD Ctrl+左键运行意图停止锁：Stop 语义专用，不被自动启停清零。
        self.hud_intent_stopped=False
        # HUD 单点「运行意图」锁存：对齐原版 intent 与「是否正在派发」分离。
        # 绿灯关门/脱战暂停只关门禁、不关意图 → 保持蓝灯；只有 Stop 才回红灯。
        self.hud_run_intent=False
        # HUD 左键蓝→绿对齐原版 Runtime:OpenGateRound 的 15 秒拉怪窗口：
        # 窗口内允许脱战派发普通技能，15 秒未进战或进战再脱战回蓝灯待命。
        self.HUD_GATE_PULL_WINDOW=15
        # HUD 推荐图标/名称固定：记住最近一次由公开候选确认的技能，公开帧短暂过期
        # 或APL暂时无候选时沿用，避免显示层在技能图标与职业图标之间来回跳。仅在
        # 新的明确候选到达时更新；存储层名称/图标目录本身已是只增不覆盖。
        self._last_recommendation=None  # (spell_id, name, attack, icon)
        self._spell_name_dirty=False
        # 启动后只做一次：首帧动作栏可用时自动校准并保存工作区。
        self._startup_workspace_synced=False
        self.observation_status='DISCONNECTED'; self.observation_reason='等待观察'
        self._observation_state_class=None; self._observation_degraded_since=None; self._last_issue_observation=None
        self.protection=None; self.maintenance_run=SingleAttempt(); self.maintenance_config=None; self.maintenance_lease=None; self.maintenance_audit=None; self.maintenance_journal=PendingJournal(); self.maintenance_last_block=None
        self.maintenance_active=False; self.maintenance_receipt=ReceiptMatcher(); self.maintenance_request_id=None
        self.maintenance_receipt_epoch=None; self.maintenance_receipt_state=None; self.maintenance_input_sent=False; self.maintenance_retry_at=None
        # 增益全局优先于APL/列表的可选层：与APL共用保护与账本，仅在APL空闲且增益明确可用时插入一次尝试。
        self.maintenance_layer_active=False; self.maintenance_layer_attempt=False; self.maintenance_layer_blocking=False
        self.maintenance_layer_pending_start=False
        self.priority_run=SingleAttempt(); self.priority_config=None; self.priority_audit=None; self.priority_last_block=None
        self.priority_receipt=ReceiptMatcher(); self.priority_request_id=None; self.priority_receipt_epoch=None; self.priority_receipt_state=None; self.priority_input_sent=False
        self.priority_active=False; self.priority_retry_at=None; self.priority_usage_counts={}; self.priority_row_index=None
        self.preemption=PreemptionController()
        self.cast_tail=CastTailController(lead=self.app_settings.get('predispatch_lead',0.3))
        # 提前发出的按键与当前在途尝试同时存在：用独立的尝试账本与回执匹配器，
        # 避免占用主账本唯一的在途槽，也不把预派发结果误记成当前施法的回执。
        try:
            self.predispatch_journal=PendingJournal(path=Path(self.maintenance_journal.path).with_name('predispatch-pending-v1.json'))
        except Exception:
            self.predispatch_journal=PendingJournal()
        # 启动时按已有审计日志回填此前被误留证、但公开回执已经明确的记录。
        self._reconcile_deferred_receipts()
        self.predispatch=None; self.predispatch_last_block=None
        self.priority_owned_cast=None; self.priority_preempt_followup=None; self.preemption_last_sent=None
        self.priority_tail_intent=None; self.priority_predispatch_step=None
        # 方案E：读条尾部两阶段——预热缓存（读条早期冻结候选与 wakeAt），到点才发键。
        self.priority_tail_handoff=None
        self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
        self.priority_paused_config=None; self.priority_paused_reason=None
        self.sequence_paused_config=None; self.sequence_paused_reason=None
        self._save_runtime_snapshot=None
        self.priority_group_consumed=set(); self.priority_group_consumed_target=None
        self.priority_trigger_policy=TriggerPolicyState(); self.priority_pending_trigger=None
        self.priority_combat_state=None; self.priority_combat_session=None
        self.priority_target_generation=None; self.priority_target_change_pending=None
        self.priority_target_rebase_pending=False
        self.sequence_config_mode=None
        self.dispatch_kind='priority'; self.sequence_run=ListLoopRun(); self.sequence_last_block=None
        self.cast_history=CastHistory()
        self._internal_cd_watchlist_source=None; self._internal_cd_watchlist_cache={}
        self.spellbook_catalogs=[]; self.spellbook_rows=[]; self.spellbook_snapshot=None; self.resource_progress=None
        self.performance=RuntimePerformance(self.root/'logs')
        self.observer=Observer(self.root/'logs',protocol=10,performance=self.performance,
            capture_backend=self.app_settings['capture_backend'],
            log_max_bytes=self.app_settings['log_file_size_mb']*1024*1024,
            log_retention_days=self.app_settings['log_retention_days']) if observe else None; self.assets=AssetService(self.root,self)
        self.setWindowTitle('Tactic Echo Console'); self.resize(1180,760); self.setStyleSheet(STYLE)
        self.settings=QSettings(str(self.root/'layout.ini'),QSettings.Format.IniFormat)
        self.game_root=self.settings.value('game/root','')
        if self.game_root: self.assets.set_game_root(self.game_root)
        self._build()
        from .hud_controller import HudController
        self.hud_controller=HudController(self)
        # 【临时探针·验证后删除】奥冲四格层数：只在诊断面板显示并落独立会话日志。
        from .arcane_stack_probe import Probe as ArcaneStackProbe
        self.arcane_stack_probe=ArcaneStackProbe(self._session_log(self.root/'arcane-stack-probe'))
        # 奥冲层数窗口：首次 debuff 起 18 秒硬清零，四格 NULL 战斗中沿用/脱战按 0；
        # 供 APL 判定与预派发前瞻门槛共用同一份真值。
        from arcane_stack_window import ArcaneStackWindow
        self.arcane_stack_window=ArcaneStackWindow()
        # arcane_stack_hold 保留为空占位以兼容旧诊断调用；实际层数以 window 为准。
        self.arcane_stack_hold=None
        self.refresh_plans()
        self.icon_timer=QTimer(self); self.icon_timer.setSingleShot(True); self.icon_timer.timeout.connect(self.update_icons)
        self.assets.changed.connect(self.queue_icon_refresh); self.assets.failed.connect(lambda reason:self.statusBar().showMessage('资源处理失败：'+reason,10000))
        self.assets.manifest_loaded.connect(self.on_manifest_loaded)
        self.assets.spellbooks_ready.connect(self.on_spellbooks_ready)
        self.assets.performance_ready.connect(self.on_performance_ready)
        self.assets.sync_progress.connect(self.on_resource_sync_progress)
        self.assets.sync_finished.connect(self.on_resource_sync_finished)
        self.assets.sync_failed.connect(self.on_resource_sync_failed)
        self.hud.performance=self.performance
        app=QApplication.instance()
        if app and app.primaryScreen():
            screen=app.primaryScreen(); geometry=screen.geometry()
            self.performance.set_environment(**{"桌面分辨率":f"{geometry.width()}×{geometry.height()}",
                "Windows DPI":round(screen.logicalDotsPerInch()),"屏幕设备缩放":screen.devicePixelRatio()})
        if self.game_root: self.assets.load_probe_data()
        if self.settings.value('assets/manifest'): self.assets.load_manifest(self.settings.value('assets/manifest'))
        if self.settings.value('window/geometry'): self.restoreGeometry(self.settings.value('window/geometry'))
        if self.settings.value('window/splitter'): self.split.restoreState(self.settings.value('window/splitter'))
        self._ensure_splitter_panes()
        self._constrain_to_screen()
        if self.settings.value('hud/position') is not None: self.hud.move(self.settings.value('hud/position'))
        mini=self.settings.value('hud/mini',False,type=bool); locked=self.settings.value('hud/locked',False,type=bool)
        self.hud_mini.setChecked(mini); self.hud_lock.setChecked(locked)
        hud_mode=self.settings.value('hud/mode','mini' if mini else 'standard')
        self.hud.set_mode(hud_mode if hud_mode in self.hud.SIZES else 'standard')
        self.hud.preview_enabled=self.settings.value('hud/preview',True,type=bool)
        self.hud.mode_changed.connect(self.save_hud_mode)
        scale=self.settings.value('hud/scale',1.0,type=float)
        if 0.5<=scale<=2: self.hud.set_scale(scale)
        self.timer=QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(self.app_settings['poll_interval_ms'])
        from tek_io.windows_foreground import WindowsForegroundDetector
        self.hud_foreground=WindowsForegroundDetector(allowed_process_names=('wow.exe','wowb.exe','wowclassic.exe','wowclassicb.exe','world of warcraft.exe'))
        self.hud_enabled=True
        self.hud_visibility_timer=QTimer(self); self.hud_visibility_timer.timeout.connect(self.sync_hud_visibility); self.hud_visibility_timer.start(100)
        self.performance_timer=QTimer(self); self.performance_timer.timeout.connect(self._tick_performance_and_name_catalog); self.performance_timer.start(1000)
        if self.observer and self.app_settings['auto_start_observation']:
            self.observer.start()
        elif hasattr(self,'observe_action'):
            self.observe_action.setText('启动公开状态观察')
        if self.app_settings_store.load_error:
            self.statusBar().showMessage('软件设置文件读取异常；本次使用安全默认值，保存设置后会重建',10000)
        app=QApplication.instance()
        if app: app.focusChanged.connect(self._focus_disarms)
        if observe:self.collect_legacy_unknown()
        self.sync_dispatch_toggle()
        self.issue_timer=QTimer(self);self.issue_timer.timeout.connect(self.update_issue_count);self.issue_timer.start(1000)
        self.update_issue_count()
        if observe:
            import threading
            threading.Thread(target=self.issue_collector.import_logs,args=(self.root,),daemon=True).start()
            from .tray import WorkbenchTray
            self.tray_controller=WorkbenchTray(self)

    def _ensure_splitter_panes(self):
        """保证三栏都在且不会因历史 splitter 状态被挤成 0 宽。

        restoreState 会恢复上次保存的 splitter 比例；若当时右栏被拖到极窄/隐藏，
        恢复后策略栏看起来「消失」。这里给每栏设最小宽，并对异常窄的布局重置为
        默认比例；宽度变化时再按最小宽重新分配，保证任何一栏都可见。
        """
        split=getattr(self,'split',None)
        if split is None or split.count()<3: return
        # QSplitter 默认允许子控件折叠到 0（childrenCollapsible=True），会无视
        # minimumWidth 把任一栏拖没——这是右栏「消失」的根因。关闭折叠后，
        # 鼠标拖拽与 restoreState 都会被钉在 minimumWidth 上。
        split.setChildrenCollapsible(False)
        minimums=SPLIT_PANE_MIN_WIDTH
        for i in range(min(split.count(),len(minimums))):
            split.widget(i).setMinimumWidth(minimums[i])
        sizes=split.sizes()
        # 只重置「明显被挤没」的异常状态，不打扰用户正常的比例调整。
        if any(w < max(60, minimums[i]//3) for i,w in enumerate(sizes[:len(minimums)])):
            split.setSizes(list(SPLIT_PANE_DEFAULT_SIZE))

    def _constrain_to_screen(self):
        app=QApplication.instance()
        screen=self.screen() or (app.primaryScreen() if app else None)
        if not screen: return
        available=screen.availableGeometry()
        max_width=max(480,min(1280,available.width()-32))
        max_height=max(400,min(900,available.height()-32))
        # 窗口最小宽至少容纳三栏最小宽之和，否则最小窗口下按钮被挤压省略。
        needed=sum(SPLIT_PANE_MIN_WIDTH)+40
        self.setMinimumSize(min(needed,max_width),min(620,max_height))
        self.setMaximumSize(max_width,max_height)
        self.resize(min(max(self.width(),self.minimumWidth()),max_width),
                    min(max(self.height(),self.minimumHeight()),max_height))
        frame=self.frameGeometry()
        x=max(available.left(),min(frame.left(),available.right()-frame.width()+1))
        y=max(available.top(),min(frame.top(),available.bottom()-frame.height()+1))
        self.move(x,y)

    def _dispatch_start_readiness(self,journal_exists=None):
        # 领域判断已抽到 dispatch_readiness 服务（ARCH-01）；这里只采集只读快照并委托。
        # journal_exists 为 _poll_once 本帧已取的副本；无参时沿用自行读取，兼容既有入口。
        pending=self.maintenance_journal.exists() if journal_exists is None else journal_exists
        ctx=ReadinessContext(
            maintenance_active=bool(self.maintenance_active),
            priority_active=bool(self.priority_active),
            error_locked=bool(self.protection and getattr(self.protection,'error_locked',False)),
            journal_exists=pending,
            workspace_error=self.workspace.error,
            workspace_dirty=bool(self.workspace.dirty),
            workspace_saved=self.workspace.saved,
            workspace_data=self.workspace.data,
            selected=self.selected,
            current_class=self.current_class,
        )
        return dispatch_start_readiness(ctx)

    def _dispatch_game_gate(self):
        # 领域判断已抽到 dispatch_readiness 服务；这里只从只读公开帧取控制区。
        fields=self.latest_fields
        control=fields.get('游戏派发控制') if isinstance(fields,dict) else None
        maintenance=bool(getattr(self,'maintenance_active',False)
                         or getattr(self,'maintenance_layer_active',False) or getattr(self,'maintenance_layer_attempt',False)
                         or (getattr(self,'selected',None) and self.selected[0]=='增益与紧急'))
        return dispatch_game_gate(control,fields,maintenance=maintenance)

    def _dispatch_semi_key_value(self):
        return self.dispatch_semi_key if self.dispatch_mode=='semi' else None

    def _apply_semi_key(self):
        if self.protection is None: return
        configure=getattr(self.protection,'configure_semi_auto',None)
        if callable(configure): configure(self._dispatch_semi_key_value())

    def set_dispatch_semi_key(self):
        if not hasattr(self,'semi_key_combo') or not hasattr(self,'dispatch_state'): return
        self.dispatch_semi_key=self.semi_key_combo.currentData()
        self._apply_semi_key(); self.sync_dispatch_toggle()

    def set_dispatch_mode(self):
        if not hasattr(self,'dispatch_mode_combo') or not hasattr(self,'dispatch_state'): return
        mode=self.dispatch_mode_combo.currentData()
        if mode not in DISPATCH_MODES: mode='manual'
        self.dispatch_mode=mode
        # 游戏端 semi_key 只作为首次默认值；之后完全由 QT 下拉框控制。
        if mode=='semi' and not self.dispatch_semi_key:
            control=(self.latest_fields.get('游戏派发控制') if isinstance(self.latest_fields,dict) else None)
            default=(control.get('semi_key') if isinstance(control,dict) and control.get('quality')=='VALID' else None)
            if default in SemiAutoTrigger.KEYS:
                index=self.semi_key_combo.findData(default)
                if index>=0:
                    self.semi_key_combo.blockSignals(True); self.semi_key_combo.setCurrentIndex(index); self.semi_key_combo.blockSignals(False)
        self.semi_key_combo.setEnabled(mode=='semi')
        if mode=='stop':
            self.stop_current_dispatch()
            self.hud_intent_stopped=True
        else:
            self.hud_gate_standby=False
            self.hud_intent_stopped=False
        self.auto_paused=False; self.auto_last_combat=None
        self._apply_semi_key(); self.sync_dispatch_toggle()

    def _drive_hud_standby(self,fields,journal_pending=False):
        """HUD 蓝灯待命：进战且实时门禁允许时自动转绿立即派发（手动与自动模式均适用）。

        只复用既有 toggle_dispatch(True) 启动链与就绪判定，不新增发键路径；
        红灯、停止／半自动模式和旧临时开门轮次期间不介入。
        """
        if self.dispatch_mode in ('stop','semi'): return
        if self.hud_intent_stopped or not self.hud_run_intent: return
        if self._hud_round_active() or self.hud_gate_round is not None: return
        if not isinstance(fields,dict) or fields.get('战斗')!=1: return
        mode_ok,_=dispatch_mode_gate(self.dispatch_mode,self._dispatch_semi_key_value())
        if not mode_ok: return
        ready,_=self._dispatch_start_readiness(journal_pending)
        if not ready: return
        self.toggle_dispatch(True)

    def _drive_auto_mode(self,fields,journal_pending=False):
        """自动启动模式：进战斗自动开始；脱战暂停普通派发，增益维护脱战继续补增益／用物品。"""
        if self.dispatch_mode!='auto': return
        # HUD Ctrl+左键的 Stop 意图是硬停止：未再次点击恢复前，自动模式不得重新 arm。
        if self.hud_intent_stopped: return
        combat=1 if isinstance(fields,dict) and fields.get('战斗')==1 else 0
        # HUD 右键关门／单发后的待机是显式手动意图：同场战斗中不替用户重新开门。
        # 但待机不能跨战斗轮次永久锁死：一旦脱战（combat 由 1 变 0），清除待机与
        # 本场暂停标记，让下一场战斗按自动模式正常重新开门。这与
        # dispatch_mode_auto_action 的“paused 脱战即清除”口径一致。
        if self.hud_gate_standby:
            if combat==self.auto_last_combat: return
            if combat==1: return
            self.hud_gate_standby=False; self.hud_single_shot=False
            self.auto_paused=False
        active=bool(self.maintenance_active or self.priority_active)
        combined_requested=bool(self.selected and self.selected[0] in ('优先级推荐','列表循环')
            and isinstance(self.selected[1],str)
            and self._maintenance_priority_configured(self.selected[1].split(':')[0]))
        combined=bool(self.maintenance_layer_active or self.maintenance_layer_attempt or combined_requested)
        maintenance=bool(self.maintenance_active or (self.selected and self.selected[0]=='增益与紧急') or combined)
        if combat!=self.auto_last_combat:
            self.auto_last_combat=combat; self.auto_paused=False
            if combat!=1 and self.priority_active and not combined:
                self.pause_priority('自动模式：脱战暂停')
            return
        ready,_=self._dispatch_start_readiness(journal_pending)
        action,reason=dispatch_mode_auto_action('auto',combat,active,ready,self.auto_paused,maintenance=maintenance)
        if action=='start':
            kind=self.selected[0] if self.selected else None
            try:
                if kind=='增益与紧急': self.arm_maintenance()
                elif kind=='优先级推荐': self.arm_priority_once()
                elif kind=='列表循环': self.arm_sequence()
            except Exception as exc:
                self.statusBar().showMessage('自动启动失败：'+str(exc),5000)
        elif action=='pause':
            if self.priority_active and not combined: self.pause_priority(reason)
            elif self.maintenance_active and not maintenance: self.stop_maintenance(reason)

    def sync_dispatch_toggle(self,journal_exists=None):
        # journal_exists 由 _poll_once 传入本帧已取的本地副本；无参调用仍自行读取，兼容既有入口。
        if not hasattr(self,'dispatch_toggle'): return
        pending=self.maintenance_journal.exists() if journal_exists is None else journal_exists
        ready,reason=self._dispatch_start_readiness(pending)
        # 全部豁免口径：账本 pending 与 error_locked 都不再作为门禁/等待提示，
        # 领域判定已移除这两类阻断；这里不再注入“等待回执/暂不派发”措辞。
        mode_ok,mode_reason=dispatch_mode_gate(self.dispatch_mode,self._dispatch_semi_key_value())
        selected_kind=self.selected[0] if self.selected else None
        error_locked=bool(self.protection and getattr(self.protection,'error_locked',False))
        maintenance_active=bool(self.maintenance_active)
        priority_active=bool(self.priority_active)
        active=maintenance_active or priority_active
        if hasattr(self,'semi_key_combo') and self.semi_key_combo.isEnabled()!=(self.dispatch_mode=='semi'):
            self.semi_key_combo.setEnabled(self.dispatch_mode=='semi')
        self.dispatch_toggle.blockSignals(True)
        self.dispatch_toggle.setChecked(active)
        if maintenance_active:
            # 派发按钮统一表达三种运行状态：正在派发 / 派发待命 / 派发暂停；具体
            # 方案类型与暂停原因放在 tooltip 与状态行，按钮只承载状态色块与状态文案。
            label='正在派发'
            waiting_receipt=self.maintenance_run.phase=='LOCKED' and self.maintenance_input_sent
            short_state='运行中：持续增益维护'+('（等待精确施法回执）' if waiting_receipt else '')
            tooltip='点击暂停持续增益维护；停止后不再发起新尝试，在途尝试仍等待精确回执，未决持久锁不会自动解除。'
        elif priority_active:
            label='正在派发'
            kind='列表循环' if self.dispatch_kind=='sequence' else '优先级推荐'
            detail=self.sequence_status.text() if self.dispatch_kind=='sequence' else self.priority_status.text()
            prefix='列表循环派发：' if self.dispatch_kind=='sequence' else '优先级派发：'
            if isinstance(detail,str) and detail.startswith(prefix): detail=detail[len(prefix):]
            short_state='运行中：'+kind+(' · 增益优先' if self.maintenance_layer_active else '')+(' · '+detail if detail else '')
            tooltip=('暂停当前派发并保留运行进度；使用“继续派发”恢复。'+(('当前启用增益优先于APL：有明确可用增益时先补增益，再执行'+kind+'。') if self.maintenance_layer_active else ''))
        # 全部豁免口径：pending（回执未决）与 error_locked 都不再阻断启动、也不再
        # 显示“等待回执/已锁定/不可启动”。这两类只作独立留证与诊断记录，按钮按
        # 正常方案走下面的可启动分支；用户已明确要求任何问题都不暂停派发。
        elif selected_kind=='增益与紧急' and self.maintenance_run.phase=='LOCKED' and self.maintenance_run.attempted:
            label='增益维护已停止'; short_state='上次尝试已锁定；需要核查后再启动'
            tooltip='未确认回执不会自动重发。只有确认输入函数未调用时，才能人工重新启动；调用后结果未知必须先检查日志并核查解除。'
        elif selected_kind=='增益与紧急':
            label='派发待命' if ready else '点击启动'
            short_state='增益与紧急：'+('可启动' if ready else reason)
            tooltip='点击启动持续增益维护；候选按列表顺序逐项复核，且每次输入都需精确施法回执。'+('' if ready else ' '+reason)
        elif selected_kind=='列表循环':
            resume=(self.sequence_paused_config is not None and self.selected and
                self.sequence_paused_config[:3]==(self.selected[1].split(':')[0],self.selected[2],self.selected[3]))
            label='派发待命' if ready else '点击启动'
            short_state='列表循环：'+('可启动' if ready else reason)
            tooltip=('点击继续同一已保存方案并保留列表进度。' if resume else '点击启动当前选中的已保存列表循环方案。')+('' if ready else ' '+reason)
        elif selected_kind=='优先级推荐':
            resume=(self.priority_paused_config is not None and self.selected and
                self.priority_paused_config==(self.selected[1].split(':')[0],self.selected[2],self.selected[3]))
            label='派发待命' if ready else '点击启动'
            short_state='APL 优先级：'+('可启动' if ready else reason)
            tooltip=('点击继续同一已保存方案并保留策略历史。' if resume else '点击启动当前选中的已保存优先级方案。')+('' if ready else ' '+reason)
        else:
            label='点击启动'; short_state='请选择增益与紧急、APL 或列表循环方案'
            tooltip=reason
        if not mode_ok:
            label='停止模式' if self.dispatch_mode=='stop' else mode_reason
            short_state=mode_reason
            tooltip=mode_reason+'；游戏端门禁已旁路，运行模式由本机管理。'
        self.dispatch_toggle.setText(label)
        self.dispatch_toggle.setToolTip(tooltip)
        self.dispatch_toggle.setEnabled(mode_ok and (active or ready))
        # 色块三态：绿=正在派发(checked)、蓝=派发待命(可点击)、红=点击启动(未就绪)。
        # 用动态属性驱动 QSS，disabled 时不覆盖 stop/半自动模式的禁用灰。
        toggle_state='dispatch' if active else ('standby' if ready and mode_ok else 'paused')
        self.dispatch_toggle.setProperty('dispatchState',toggle_state)
        self.dispatch_toggle.style().unpolish(self.dispatch_toggle); self.dispatch_toggle.style().polish(self.dispatch_toggle)
        if active: brief_state='工作台：派发中'
        elif not mode_ok: brief_state='工作台：停止' if self.dispatch_mode=='stop' else '工作台：未放行'
        elif '已停止' in label: brief_state='工作台：已停止'
        else: brief_state='工作台：可启动' if ready else '工作台：未就绪'
        full_state='工作台：'+short_state
        if not mode_ok: full_state+='；'+mode_reason
        self._set_compact_status(self.dispatch_state,brief_state,full_state,150)
        gate=self._dispatch_game_gate()
        if hasattr(self,'dispatch_readiness'):
            mode_text=MODE_LABELS.get(self.dispatch_mode,self.dispatch_mode)
            full_readiness=('模式：'+mode_text+'  ｜  本地启停：'+
                            ('运行中' if active else ('可启动（'+reason+'）' if ready else '不可启动（'+reason+'）'))+
                            '  ｜  游戏门禁：'+gate)
            brief_readiness=mode_text+' · '+('运行中' if active else ('可启动' if ready and mode_ok else '未就绪'))
            tip='游戏端门禁已旁路为常开（静态许可）；何时开始/暂停由本机模式决定。所有模式均检查观察新鲜度、人工按键占用、按键恢复和魔兽前台目标；半自动模式另需实体触发键授权。SendInput 仅在完整保护复核通过后调用。'
            diagnostics=getattr(self.protection,'diagnostics',None)
            if callable(diagnostics):
                try:
                    snapshot=diagnostics(); rate=snapshot.get('rate_limiter',{}); failures=snapshot.get('dispatch_failures',{})
                    tip+=' 当前频率 '+str(rate.get('used_global','?'))+'/'+str(rate.get('max_per_second','?'))+' 次/秒；近5秒输入异常 '+str(failures.get('recent_failures','?'))+'/'+str(failures.get('threshold','?'))+'。'
                except Exception: pass
            self._set_compact_status(self.dispatch_readiness,brief_readiness,full_readiness+' ｜ '+tip,190)
        if hasattr(self,'pending_lock_banner'):
            # 实验口径（全部自动继续）：未知输入由系统自动留证并继续派发，不再向用户显示
            # “待人工核查/核查并解除旧锁定”横幅——用户不必再为任何问题原因手动解锁。
            # 只有输入保护自身的异常锁定（error_locked）才属于必须人工介入的硬故障。
            auto_continue=self.app_settings.get('continue_dispatch_on_problem',True) is True
            # 自动继续口径下未知输入由系统自动留证，不再弹“待人工核查”横幅打扰用户；
            # 仅账本不可读（UNREADABLE）或输入保护异常锁定（error_locked）保留横幅。
            state_reader=getattr(self.maintenance_journal,'state',None)
            journal_state=state_reader() if callable(state_reader) else None
            unreadable=bool(pending and journal_state=='UNREADABLE')
            # 全部豁免口径：回执 pending 与 error_locked 都不弹横幅（不要求用户介入）。
            # 仅账本本身不可读（UNREADABLE，属存储损坏而非“回执等待”）仍提示。
            show_pending_banner=bool(unreadable)
            self.pending_lock_banner.setVisible(show_pending_banner)
            if show_pending_banner:
                snapshot_reader=getattr(self.maintenance_journal,'snapshot',None)
                snapshot=snapshot_reader() if callable(snapshot_reader) else {'state':'INPUT_UNKNOWN'}
                stage=snapshot.get('state')
                outcome=snapshot.get('input_outcome')
                if stage=='UNREADABLE':
                    self.issue_collector.ingest({'event':'pending_journal_unreadable','issue_event_id':'pending-journal-unreadable'},self.issue_context())
                outcome_text={
                    'INTERFACE_ACCEPTED_GAME_PENDING':'Windows 输入接口已接受序列；仍须等待游戏公开回执',
                    'INTERFACE_PARTIAL_RESULT_UNKNOWN':'输入接口报告部分输入；游戏结果未知',
                    'INTERFACE_EXCEPTION_RESULT_UNKNOWN':'输入接口异常；游戏结果未知',
                    'INTERFACE_REJECTED_BEFORE_NATIVE_CALL':'接口在原生发送前拒绝；本次仍保留核查记录',
                    'INTERFACE_REPORTED_FAILURE_RESULT_UNKNOWN':'接口报告失败；游戏结果未知',
                }.get(outcome,'输入接口调用后结果未知')
                if stage=='INPUT_CALLING': stage_text='输入函数可能已调用；中断时无法确定接口是否实际调用'
                elif stage=='INPUT_UNKNOWN': stage_text=outcome_text
                elif stage=='PREPARED': stage_text='记录已封存；等待调用输入器，当前记录本身不表示已派发'
                elif stage=='UNREADABLE': stage_text='待处理记录不可读取'
                else: stage_text='存在待核查输入尝试'
                if active and not error_locked:
                    message='正在等待回执（未锁定）：'+stage_text+'；技能 ID '+str(snapshot.get('spellID','未知'))+'。'
                else:
                    receipt=self.maintenance_receipt if snapshot.get('source')=='maintenance' else self.priority_receipt
                    detail=(str(receipt.failure_code)+'：'+receipt.reason) if receipt.failure_code else receipt.reason
                    message='已停止，待人工核查：'+stage_text+'；技能 ID '+str(snapshot.get('spellID','未知'))+'。'+detail+'。请核对游戏状态和按键释放；解除锁定不会认定旧施法成功。'
            elif error_locked:
                message='输入保护处于异常锁定。请先核查实验日志和按键状态；手动恢复不会自动派发。'
            if show_pending_banner:
                self.pending_lock_label.setText(message)
            # 全部豁免口径：回执 pending 与 error_locked 都不显示手动解锁按钮。
            self.pending_lock_action.setVisible(show_pending_banner)
            self.pending_lock_action.setEnabled(not maintenance_active and not priority_active)
        if hasattr(self,'dispatch_stop_button'):
            self.dispatch_stop_button.setEnabled(maintenance_active or priority_active or
                self.priority_paused_config is not None or self.sequence_paused_config is not None)
        if hasattr(self,'dispatch_reset_button'):
            self.dispatch_reset_button.setEnabled(not pending and
                (priority_active or self.priority_paused_config is not None or self.sequence_paused_config is not None))
        self.dispatch_toggle.blockSignals(False)
        self.update_lifecycle_notice()
        if hasattr(self,'hud'):
            self.sync_hud()

    def update_lifecycle_notice(self):
        """只读展示生命周期公开状态与抢占停止宏结果；不参与派发门禁。"""
        if not hasattr(self,'lifecycle_notice'): return
        snapshot={}
        if self.protection:
            reader=getattr(self.protection,'diagnostics',None)
            if callable(reader):
                try: snapshot=reader() or {}
                except Exception: snapshot={}
        health=snapshot.get('monitor_health'); locked=snapshot.get('error_locked') is True
        if not snapshot: protection='未启动'
        elif locked: protection='异常锁定，需人工核查'
        elif health=='未启动': protection='未启动'
        elif health is None: protection='正常'
        else: protection='监控异常：'+str(health)
        parts=['物理输入保护：'+protection,
               '人工按键代次：'+str(snapshot.get('manual_epoch')),
               '观察帧：'+('新鲜' if snapshot.get('frame_fresh') is True else '未就绪或过期')]
        if getattr(self.priority_receipt,'foreign_cast_observed',False):
            parts.append('其他技能事件：已观察到（仅诊断，非本次输入归因，不自动暂停运行意图）')
        else:
            parts.append('其他技能事件：未观察到')
        # 停止宏、精确读条与主施法剩余时间均来自游戏内公开观察（第十版 AP）。
        life=(self.latest_fields or {}).get('生命周期观察') if isinstance(getattr(self,'latest_fields',None),dict) else None
        if isinstance(life,dict):
            stop=life.get('停止宏'); cast=life.get('当前施法')
            parts.append('停止宏：'+('已检测到唯一绑定 token '+str(stop.get('token')) if isinstance(stop,dict)
                                    else '未检测到公开唯一绑定'))
            if isinstance(cast,dict):
                kind=cast.get('kind')
                if kind in ('cast','channel'):
                    parts.append('精确读条：'+('普通' if kind=='cast' else '引导')+' '+str(cast.get('spellID'))+
                                 ' '+str(cast.get('startMS'))+'–'+str(cast.get('endMS'))+'ms')
                else:
                    parts.append('精确读条：'+('空闲' if kind=='idle' else '未知'))
            observe=(self.latest_fields or {}).get('施法观察') if isinstance(getattr(self,'latest_fields',None),dict) else None
            if isinstance(observe,dict) and isinstance(observe.get('自身剩余'),tuple):
                parts.append('剩余时间视觉区间：'+str(observe['自身剩余'])+'秒（NATIVE_VISUAL）')
        else:
            parts.extend(('停止宏：等待第十版 AP 公开观察',
                          '精确读条：等待第十版 AP 公开观察'))
        controller=getattr(self,'preemption',None)
        if controller is not None:
            parts.append('抢占停止宏：'+str(getattr(controller,'serial',0))+' 次｜'+
                str(getattr(controller,'last_reason',None) or '等待候选'))
        tail=getattr(self,'cast_tail',None)
        if tail is not None:
            parts.append('读条尾部/预派发：提前 '+format(getattr(tail,'lead',0.2),'.1f')+' 秒｜'+
                str(getattr(tail,'serial',0))+' 次｜'+
                str(getattr(tail,'last_reason',None) or '等待候选'))
        pending=getattr(self,'predispatch',None)
        parts.append('预派发在途：'+('技能 '+str(pending.get('spellID'))
            +'，独立回执 '+str(getattr(pending.get('receipt'),'state','IDLE'))
            if isinstance(pending,dict) else '无'))
        parts.append('takeover：原版游戏内人工施法接管字段未纳入本实验自动链')
        text=' ｜ '.join(parts)
        if self.lifecycle_notice.text()!=text: self.lifecycle_notice.setText(text)

    @staticmethod
    def _hud_game_mode(fields):
        control=fields.get('游戏派发控制') if isinstance(fields,dict) else None
        if not isinstance(control,dict) or control.get('quality')!='VALID': return '未知'
        return {'manual':'手动','auto':'自动','semi':'半自动','stop':'停止'}.get(control.get('mode'),'未知')

    def _hud_run_state(self,snapshot):
        if self.maintenance_active: return '运行中 · 增益维护'
        if self.priority_active:
            kind='列表循环' if self.dispatch_kind=='sequence' else 'APL优先级'
            if self.maintenance_layer_active: kind+=' · 增益优先'
            return '运行中 · '+kind
        pending=snapshot.get('state')
        if pending in ('INPUT_CALLING','INPUT_UNKNOWN','UNREADABLE'): return '待核查锁定'
        if self.protection and getattr(self.protection,'error_locked',False): return '异常锁定'
        if self.sequence_paused_config is not None: return '已暂停 · 列表循环'
        if self.priority_paused_config is not None: return '已暂停 · APL优先级'
        return '已停止'

    def _hud_spell_name(self,spell_id):
        if type(spell_id) is not int or spell_id<=0: return '未知技能'
        names={action.get('name') for action in self.actions
               if isinstance(action,dict) and action.get('id')==spell_id
               and action.get('kind') in ('spell','macro')
               and isinstance(action.get('name'),str) and action.get('name') not in ('','名称未知')}
        if len(names)==1: return next(iter(names))
        if self.selected and len(self.selected)>3 and isinstance(self.selected[3],dict):
            for row in self.selected[3].values():
                if isinstance(row,dict) and row.get('spellID')==spell_id:
                    name=row.get('name')
                    if isinstance(name,str) and name not in ('','名称未知'): return name
        # 固化目录兜底：旧等级 ID 离开动作栏后仍可反查到历史观察名。
        catalog_name=get_spell_name_catalog().name_of(spell_id)
        if catalog_name: return catalog_name
        return f'法术 {spell_id}'

    def _hud_current_cast(self,fields,fresh):
        if not fresh or not isinstance(fields,dict): return '未知'
        state=fields.get('施法')
        if state==0: return '空闲'
        if state not in (1,2): return '未知'
        label='施法中' if state==1 else '引导中'
        event_state=fields.get('施法事件观察')
        events=event_state.get('事件') if isinstance(event_state,dict) else None
        if (isinstance(event_state,dict) and event_state.get('来源')=='PUBLIC'
                and event_state.get('身份版本')==2 and isinstance(events,(list,tuple)) and events):
            valid_events=[event for event in events if isinstance(event,dict)
                          and type(event.get('序号')) is int and type(event.get('类型')) is int]
            latest=max(valid_events,key=lambda event:event['序号'],default=None)
            expected_kind=4 if state==1 else 6
            if (isinstance(latest,dict) and latest.get('类型')==expected_kind
                    and type(latest.get('技能ID')) is int and latest.get('技能ID')>0):
                return f'{self._hud_spell_name(latest["技能ID"])}（{label}）'
        return label

    def _hud_current_dispatch(self,snapshot):
        stage=snapshot.get('state')
        if stage=='CLEAR': return '未派发'
        if stage=='UNREADABLE': return '待核查记录不可读'
        spell_id=snapshot.get('spellID')
        name=self._hud_spell_name(spell_id)
        outcome=snapshot.get('input_outcome')
        if stage=='PREPARED': state='已封存，尚未调用'
        elif stage=='INPUT_CALLING': state='输入调用结果待确认'
        elif outcome=='INTERFACE_ACCEPTED_GAME_PENDING': state='等待游戏回执'
        elif outcome=='INTERFACE_REJECTED_BEFORE_NATIVE_CALL': state='接口拒绝，未发出'
        else: state='结果待核查'
        return f'{name} · {state}'

    def _hud_current_issue(self,fields,fresh,snapshot):
        stage=snapshot.get('state')
        outcome=snapshot.get('input_outcome')
        if stage=='UNREADABLE': return '待核查记录不可读取'
        if stage=='PREPARED': return '存在尚未调用输入器的封存记录'
        if stage=='INPUT_CALLING': return '输入调用结果未知，需人工核查'
        if stage=='INPUT_UNKNOWN':
            if outcome=='INTERFACE_ACCEPTED_GAME_PENDING': return '等待游戏公开施法回执'
            if outcome=='INTERFACE_REJECTED_BEFORE_NATIVE_CALL': return '接口发送前拒绝，需核查记录'
            detail=snapshot.get('input_reason')
            return ('输入结果未知：'+str(detail)) if detail else '输入结果未知，需人工核查'
        if self.protection and getattr(self.protection,'error_locked',False): return '输入保护异常锁定，需检查日志'
        if not fresh:
            if self.observation_status in ('VALID','OBSERVING'):
                return 'AP 观察帧已过期'
            if self.observation_status=='DISCONNECTED': return 'Format 10 观察未启动'
            return self.observation_reason or '等待新鲜观察帧'
        if not self.maintenance_active and not self.priority_active: return '无'
        mode_ok,mode_reason=dispatch_mode_gate(self.dispatch_mode,self._dispatch_semi_key_value())
        if not mode_ok: return mode_reason
        gate=self._dispatch_game_gate()
        if gate.startswith(('阻断：','未知：')): return gate
        if self.maintenance_active:
            detail=self.maintenance_status.text()
            prefixes=('增益维护：','增益实验：')
        elif self.dispatch_kind=='sequence':
            detail=self.sequence_status.text(); prefixes=('列表循环：','列表循环派发：')
        else:
            detail=self.priority_status.text(); prefixes=('优先级派发：','优先级技能组：')
        for prefix in prefixes:
            if detail.startswith(prefix):
                detail=detail[len(prefix):]
                break
        if '等待游戏门禁、APL策略与魔兽前台' in detail:
            return '等待游戏门禁、策略候选或魔兽前台'
        if '已手动启动连续评估' in detail:
            return '等待策略条件评估'
        return detail or '等待策略条件评估'

    def sync_hud(self):
        fields=self.latest_fields if isinstance(self.latest_fields,dict) else None
        stamp=fields.get('观察帧时间') if fields else None
        fresh=(self.observation_status in ('VALID','OBSERVING') and type(stamp) in (int,float)
               and 0<=time.monotonic()-stamp<=0.5)
        mode=self._hud_game_mode(fields) if fresh else '未知'
        cast=self._hud_current_cast(fields,fresh)
        snapshot_reader=getattr(self.maintenance_journal,'snapshot',None)
        if callable(snapshot_reader):
            snapshot=snapshot_reader()
        else:
            # 保持较旧测试替身与诊断适配器可用；生产 PendingJournal 提供完整快照。
            exists=getattr(self.maintenance_journal,'exists',None)
            snapshot={'state':'INPUT_UNKNOWN' if callable(exists) and exists() else 'CLEAR'}
        dispatch=self._hud_current_dispatch(snapshot)
        issue=self._hud_current_issue(fields,fresh,snapshot)
        report=self._hud_recommendation_report(fields,time.monotonic()) if fresh else {}
        recommendation_status=report.get('status','UNKNOWN')
        if recommendation_status not in ('CANDIDATE','NO_CANDIDATE'):
            issue='推荐状态：'+recommendation_status+' · '+report.get('reason','等待有效推荐')
        candidate=report.get('candidate')
        _confirmed_continuous=next((item.get('spellID') for item in report.get('rows',[])
            if item.get('spellID') in (6603,5019,75)
            and isinstance(item.get('reason'),str) and '已公开确认启动；避免重复切换' in item['reason']),None)
        if not candidate and _confirmed_continuous is not None:
            # 展示已经确认的托底攻击状态，不修改实际发键候选或重复切换攻击。
            candidate={'spellID':_confirmed_continuous}
            from binding_codes import binding_from_token
            actions=fields.get('动作目录',[]) if fields else []
            action=next((item for item in actions if item.get('id')==_confirmed_continuous and binding_from_token(item.get('key'))),None)
            if action: candidate['binding']=binding_from_token(action['key'])
        sid=candidate.get('spellID') if isinstance(candidate,dict) else None
        if sid:
            # 攻击类技能(6603 自动攻击/5019 魔杖射击/75 自动射击)固定显示实验自带默认图标，
            # 不随实时武器或清单映射变化；游戏实时武器图标都不再参与这些技能的 HUD 显示。
            from qt_prototype.assets import DEFAULT_ATTACK_ICONS
            if sid in DEFAULT_ATTACK_ICONS:
                attack_icon=getattr(self.assets,'attack_icon',None)
                default_icon=getattr(self.assets,'default_attack_icon',None)
                if callable(attack_icon):
                    hud_icon=attack_icon(sid)
                elif callable(default_icon):
                    hud_icon=default_icon()  # 兼容旧测试替身（仅 6603 语义）
                else:
                    hud_icon=self.assets.icon('spell',sid)
            else:
                hud_icon=self.assets.icon('spell',sid)
            _hud_name=self._hud_spell_name(sid); _hud_attack=(sid in DEFAULT_ATTACK_ICONS)
            self.hud.set_recommendation(hud_icon,_hud_name,attack=_hud_attack)
            # 固定最近一次已公开确认的推荐：仅候选明确时刷新，供无候选/帧过期时沿用。
            self._last_recommendation=(sid,_hud_name,_hud_attack,hud_icon)
        else:
            # 固定显示：APL 暂时无候选或公开帧短暂过期时，沿用最近一次已确认的技能
            # 图标/名称，不在技能与职业图标之间来回跳。仅当从未确认过任何候选时
            # 才回退到职业图标（职业也未知则显示占位）。与存储层"已获取即固定"一致。
            if self._last_recommendation is not None:
                _sid,_name,_attack,_icon=self._last_recommendation
                self.hud.set_recommendation(_icon,_name,attack=_attack)
            else:
                class_token=self.current_class or self.historical_class
                self.hud.set_recommendation(self.assets.class_icon(class_token),
                                            '职业图标' if class_token else '推荐未知',attack=False)
        preview_ids=[]
        for item in report.get('rows',[]):
            other=item.get('spellID')
            if item.get('result') is True and other and other!=sid and other not in preview_ids: preview_ids.append(other)
        source=''
        if self.priority_config and self.priority_active:
            source=('列表循环' if self.dispatch_kind=='sequence' else '优先级推荐')+' · '+str(self.priority_config[1])
        elif self.selected: source=str(self.selected[0])+' · '+str(self.selected[2])
        from binding_codes import binding_from_token
        binding=(candidate.get('binding') or binding_from_token(candidate.get('key'))) if candidate else ''
        cast_fraction=None
        observation=fields.get('施法观察',{}) if fresh and fields else {}
        total=observation.get('自身总时长'); remaining=observation.get('自身剩余')
        if (fields and fields.get('施法') in (1,2) and isinstance(total,(tuple,list)) and len(total)==2
                and isinstance(remaining,(tuple,list)) and len(remaining)==2
                and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in (*total,*remaining))
                and total[0]>0 and total[1]>=total[0] and remaining[1]>=remaining[0]):
            low=max(0.,min(1.,1-remaining[1]/total[0])); high=max(low,min(1.,1-remaining[0]/total[1]))
            cast_fraction=(1-high,1-low) if fields.get('施法')==2 else (low,high)
            cast+=' · 剩余 %.1f–%.1f秒' % tuple(remaining)
        self.hud.set_details(previews=[self.assets.icon('spell',other) for other in preview_ids[:2]],
            binding=binding or '',source=source,cast_fraction=cast_fraction,
            preview_enabled=self.settings.value('hud/preview',True,type=bool))
        self.hud_controller.sync(fields,fresh)
        self.hud.set_snapshot(mode,self._hud_run_state(snapshot),cast,dispatch,issue)

    def _hud_recommendation_report(self,fields,now):
        from hud_recommendation import HudRecommendation
        if not hasattr(self,'hud_recommendation'): self.hud_recommendation=HudRecommendation()
        config=self.priority_config if self.priority_active else None
        runner=None
        if config:
            token,scene,rows=config[:3]
            kind='列表循环' if self.dispatch_kind=='sequence' else '优先级推荐'
            if self.dispatch_kind=='sequence': runner=self.sequence_run
        else:
            # 显示使用已保存选用方案；浏览和未保存编辑不改变推荐身份。
            token=self.current_class
            db=self.workspace.saved
            if not token or not isinstance(db,dict):
                return {'status':'UNKNOWN','candidate':None,'rows':[],'reason':'职业或已保存方案未知'}
            scene=db.get('selectedPlans',{}).get('apl','single')
            kind='优先级推荐'
            rows=db.get('apl',{}).get('custom',{}).get(token,{}).get(scene,{})
            if db.get('enabledPlans',{}).get('apl',{}).get(scene) is not True:
                return {'status':'NO_CANDIDATE','candidate':None,'rows':[],'reason':'已保存选用方案停用'}
        if token!=self.current_class:
            return {'status':'UNKNOWN','candidate':None,'rows':[],'reason':'运行职业与实时职业不一致'}
        runtime=copy.deepcopy(self.cast_history).state_for_rows(rows,now,token)
        runtime['priority_usage_counts']=dict(self.priority_usage_counts) if config else {}
        # 显示与实际派发统一：HUD 推荐按真值口径应用奥冲门槛，
        # debuff 层数已达 APL 上限即排除奥冲行，避免“显示奥冲、实发寒冰箭”。
        runtime['arcane_stack_window']=getattr(self,'arcane_stack_window',None)
        runtime['arcane_gate_truth']=True
        if config and self.dispatch_kind=='priority':
            runtime['group_consumed']=self.priority_group_consumed
            if self.priority_group_run is not None:
                runtime['priority_group_run']=self.priority_group_run
                runtime['priority_group_index']=self.priority_group_index
        if runner is not None: runtime['priority_usage_counts']=runner.usage_counts()
        identity=(token,scene,kind,fields.get('目标代次'),fields.get('采集帧身份'))
        # 末位 True 表示 runtime 由本帧单独构造，HUD 直接读取，不再复制一份。
        return self.hud_recommendation.refresh(fields,now,identity,rows,runtime,
            self.priority_trigger_policy,(token,scene,'apl'),runner,True)

    def save_hud_mode(self,mode):
        self.settings.setValue('hud/mode',mode); self.settings.sync()

    def ap_signal_detected(self):
        """是否存在有效 AP 信号。

        口径与诊断面板一致：游戏端公开的「AP信号」即
        fields['游戏派发控制'].signal（payload[67]，TEAP 输出总闸）。
        - 无有效采集帧（STALE/INVALID/未启动）：无信号；
        - 控制块有效且 signal=False：明确无信号；
        - 控制块无效/缺失但有有效 AP 帧：按有信号处理，避免旧帧误隐藏。
        """
        if self.observation_status not in ('VALID','OBSERVING'): return False
        fields=self.latest_fields if isinstance(self.latest_fields,dict) else None
        if not fields: return False
        control=fields.get('游戏派发控制')
        if isinstance(control,dict) and control.get('quality')=='VALID':
            return bool(control.get('signal'))
        return True

    def sync_hud_visibility(self):
        try: foreground=self.hud_foreground.is_wow_foreground()
        except Exception: foreground=False
        visible=bool(self.hud_enabled and foreground and self.ap_signal_detected())
        if visible!=self.hud.isVisible(): self.hud.setVisible(visible)

    def toggle_hud_visible(self):
        self.hud_enabled=not self.hud_enabled
        self.sync_hud_visibility()

    def toggle_dispatch(self,enabled):
        if enabled:
            self._clear_hud_gate_round('工作台显式启动')
            self.hud_gate_standby=False
            self.hud_intent_stopped=False
            self.hud_run_intent=True
            if self.dispatch_mode=='auto': self.auto_paused=False
            kind=self.selected[0] if self.selected else None
            if kind=='增益与紧急': self.arm_maintenance()
            elif kind=='优先级推荐': self.arm_priority_once()
            elif kind=='列表循环': self.arm_sequence()
            else: self.statusBar().showMessage('请先选择优先级推荐或列表循环方案。',5000)
        else:
            self._clear_hud_gate_round('本地派发关闭')
            if self.dispatch_mode=='auto': self.auto_paused=True
            if self.maintenance_active:
                self.stop_maintenance('从工作台开关停止')
            elif self.priority_active:
                self.pause_priority('手动暂停')
        self.sync_dispatch_toggle()

    def _clear_hud_gate_round(self,reason):
        """清除本地开门轮次；不改变已经在途的精确回执。"""
        if self.hud_gate_round is None:return
        self.hud_gate_round=None
        if self.priority_audit:
            self.priority_audit.write('hud_gate_round_cleared',reason=reason)

    def _hud_round_active(self):
        return bool(self.priority_active or self.maintenance_active)

    def open_hud_gate_round(self):
        """HUD 左键：对齐原版 Runtime:OpenGateRound(true) 的临时开门。

        只建立进战窗口、不立即派发：进战由 _drive_hud_gate_round 启动派发，
        15 秒未进战或脱战自动关门回蓝待命。已有轮次/派发中重复点击不重开。
        """
        if self.hud_gate_round is not None or self._hud_round_active():
            # 原版：已有 gateRound 时再点左键仅保留 HUD 标记，不重复开门。
            if isinstance(self.hud_gate_round,dict): self.hud_gate_round['hud']=True
            self.statusBar().showMessage('HUD 左键：临时开门已在进行中，等待进战',4000)
            return
        if not self.selected:
            self.statusBar().showMessage('请先选择派发方案，再使用 HUD 左键临时开门',4000)
            return
        self.hud_intent_stopped=False
        self.hud_run_intent=True
        self.hud_gate_standby=True
        self.hud_single_shot=False
        self.hud_gate_round={'state':'opened','started':time.monotonic(),'hud':True}
        if self.priority_audit:
            self.priority_audit.write('hud_gate_round_opened',source='left_click')
        self.statusBar().showMessage('HUD 左键：临时开门，进战后自动派发（15 秒未进战自动关闭）',4000)

    def close_or_single_hud(self):
        """HUD 右键：对齐原版 OperateGateClose——门开/派发中关门回待命；否则单发当前推荐并保持待命。"""
        if self._hud_round_active() or self.hud_gate_round is not None:
            self._clear_hud_gate_round('HUD 右键关门')
            if self._hud_round_active(): self.toggle_dispatch(False)
            # 关门=保留运行意图回蓝待命，不置硬停止（红由 Ctrl+左键负责）。
            self.hud_intent_stopped=False
            self.hud_run_intent=True
            self.hud_gate_standby=True
            if self.dispatch_mode=='auto': self.auto_paused=True
            self.statusBar().showMessage('已关门回到蓝灯待命；右键可单发，左键可临时开门',4000)
            return
        self.dispatch_single_candidate()

    def dispatch_single_candidate(self):
        """HUD 右键单发：只消费当前优先级推荐的一次尝试，成功后不继续下一跳。"""
        if not self.selected or self.selected[0]!='优先级推荐':
            self.statusBar().showMessage('HUD 单发仅支持当前选中的优先级推荐方案',4000)
            return
        ready,reason=self._dispatch_start_readiness()
        if not ready:
            self.statusBar().showMessage('HUD 单发不可启动：'+str(reason),4000)
            return
        self.hud_single_shot=True
        self.hud_run_intent=True
        self.arm_priority_once()
        if not self.priority_active:
            self.hud_single_shot=False
        else:
            # 对齐原版 RequestHUDSkill(..., stayReady=True)：只发当前推荐一次，
            # 随后保持关门待机；自动模式不得把这次单发续成连续派发。
            self.hud_gate_standby=True
            if self.dispatch_mode=='auto': self.auto_paused=True

    def _finish_hud_single_shot(self):
        """一次精确回执终态已落定：回到待机，不启动下一跳。"""
        self.hud_single_shot=False
        self._clear_hud_gate_round('HUD 单发完成')
        self.pause_priority('HUD 单发完成')
        if self.priority_audit: self.priority_audit.write('hud_single_shot_finished')
        self.priority_status.setText('HUD 单发：当前推荐技能已完成一次尝试并回到关门待机；左键可重新开门')

    def _hud_pull_window_open(self):
        """对齐原版 Runtime:GatePullWindowOpen：15 秒拉怪窗口内允许脱战派发普通技能。"""
        gate=self.hud_gate_round
        return (isinstance(gate,dict) and gate.get('state')=='opened'
                and 0<=time.monotonic()-gate.get('started',0)<self.HUD_GATE_PULL_WINDOW)

    def _drive_hud_gate_round(self,fields):
        """每帧推进 HUD 左键 15 秒开放窗口；只读取公开战斗状态，不控制游戏门禁。"""
        gate=self.hud_gate_round
        if not isinstance(gate,dict):return
        combat=fields.get('战斗') if isinstance(fields,dict) else None
        hud=bool(gate.get('hud',False))
        if gate.get('state')=='opened':
            if combat==1:
                self.hud_single_shot=False
                if not self._hud_round_active(): self.toggle_dispatch(True)
                if self._hud_round_active():
                    # 已在派发中：不重启派发，仅从 opened 推进到 combat，并保留 HUD 归属。
                    self.hud_gate_round={'state':'combat','started':None,'hud':hud}
                    self.hud_gate_standby=True
                    self.statusBar().showMessage('临时开门轮次：进战，继续按规则派发',4000)
                else:
                    self._clear_hud_gate_round('进战后启动失败')
                    self.hud_gate_standby=False
            elif combat==0 and time.monotonic()-gate.get('started',0)>=self.HUD_GATE_PULL_WINDOW:
                self._clear_hud_gate_round('等待进战超时')
                if self._hud_round_active() and not self.maintenance_active: self.toggle_dispatch(False)
                self.hud_gate_standby=False
                self.statusBar().showMessage('临时开门轮次：15 秒内未进战，已关闭回蓝灯待命',4000)
        elif gate.get('state')=='combat' and combat==0:
            self._clear_hud_gate_round('脱战关闭轮次')
            if self._hud_round_active() and not self.maintenance_active: self.toggle_dispatch(False)
            self.hud_gate_standby=False
            self.statusBar().showMessage('临时开门轮次：已脱战，派发回到待机',4000)

    def stop_current_dispatch(self):
        # 真正停止（Stop 语义）：运行意图清零，HUD 回红灯。
        self.hud_run_intent=False
        self.hud_gate_standby=False
        if self.dispatch_mode=='auto': self.auto_paused=True
        if self.maintenance_active:
            self.stop_maintenance('用户结束运行意图')
        elif self.priority_active or self.priority_paused_config is not None or self.sequence_paused_config is not None:
            self.stop_priority('用户结束运行意图')

    def _hud_stop_to_red(self,reason):
        """HUD 硬停止公共路径：Stop 语义清进度并锁住自动重启，回红灯。"""
        self.stop_current_dispatch()
        self.hud_intent_stopped=True
        self.hud_run_intent=False
        self.hud_gate_standby=True
        self._clear_hud_gate_round(reason)
        if self.dispatch_mode=='auto': self.auto_paused=True
        self.sync_dispatch_toggle()

    def _hud_enter_standby(self,reason):
        """HUD 蓝灯待命公共路径：只恢复运行意图，不建轮次、不派发。"""
        self._clear_hud_gate_round(reason)
        self.hud_intent_stopped=False
        self.hud_run_intent=True
        self.hud_gate_standby=True
        self.hud_single_shot=False
        self.sync_dispatch_toggle()

    def hud_toggle_dispatch(self):
        """HUD Ctrl+左键：切换键，红→蓝（待命），蓝／绿→红（硬停止）。"""
        dispatching=self._hud_round_active()
        # 停止态优先：红→蓝恢复，即使测试替身残留派发标志。
        if not self.hud_intent_stopped and (dispatching or self.hud_run_intent):
            self._hud_stop_to_red('Ctrl+左键停止回红')
            return False
        self._hud_enter_standby('Ctrl+左键恢复意图')
        return True

    def hud_left_advance(self):
        """HUD 左键：红→蓝（待命）、蓝→绿（对齐原版 15 秒开放窗口并立即派发）、绿保持。"""
        dispatching=self._hud_round_active()
        if not self.hud_intent_stopped and dispatching:
            return
        if self.hud_intent_stopped or not self.hud_run_intent:
            self._hud_enter_standby('HUD 左键红转蓝')
            return
        mode_ok,mode_reason=dispatch_mode_gate(self.dispatch_mode,self._dispatch_semi_key_value())
        if not mode_ok:
            self.statusBar().showMessage('HUD 左键暂不可立即派发：'+mode_reason,4000)
            return
        # 蓝→绿与工作台「启动当前方案」走同一入口：职业、草稿、方案等就绪条件由 arm_*
        # 与轮询门禁逐项校验并给出具体原因，不在此处用 _dispatch_start_readiness 提前吞掉点击。
        self.toggle_dispatch(True)
        if self._hud_round_active():
            # 对齐原版 Runtime:OpenGateRound：脱战左键开 15 秒拉怪窗口，窗口内允许
            # 脱战派发普通技能；15 秒未进战由 _drive_hud_gate_round 关轮次回蓝待命。
            self.hud_gate_round={'state':'opened','started':time.monotonic(),'hud':True}
            self.hud_gate_standby=True
            if self.priority_audit:
                self.priority_audit.write('hud_gate_round_opened',source='left_advance')

    def hud_hard_stop(self):
        """HUD 右键：停止键，任意灯一律转红，硬停止且不再派发。"""
        self._hud_stop_to_red('HUD 右键硬停止')

    def reset_dispatch_progress(self):
        if self.maintenance_journal.exists():
            self.statusBar().showMessage('存在待人工核查的输入尝试；先核查，不清除运行记录。',8000)
            return
        if not (self.priority_active or self.priority_paused_config is not None or self.sequence_paused_config is not None):
            return
        answer=QMessageBox.question(self,'重置运行进度','重置当前运行游标、技能组、触发额度及精确成功历史？已保存方案、工作区草稿和人工内置 CD 观察历史会保留。',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes: return
        kind=self.dispatch_kind
        self.stop_priority('用户重置运行进度')
        if kind=='sequence':
            if self.sequence_run.rows: self.sequence_run.reset('用户重置运行进度')
            self.sequence_paused_config=None; self.sequence_paused_reason=None
        elif kind=='priority':
            self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
            self.priority_group_consumed.clear(); self.priority_group_consumed_target=None
            self.priority_trigger_policy=TriggerPolicyState(); self.priority_pending_trigger=None
            self.priority_usage_counts={}; self.priority_combat_state=None; self.priority_combat_session=None
            self.priority_target_generation=None; self.priority_target_change_pending=None
            self.priority_paused_config=None; self.priority_paused_reason=None
            if self.current_class: self.cast_history.begin_runtime(self.current_class)
        self.priority_run=SingleAttempt(); self.priority_config=None; self.priority_request_id=None
        self.priority_receipt=ReceiptMatcher(); self.priority_input_sent=False; self.priority_retry_at=None
        self.sync_dispatch_toggle()

    def _action(self,menu,name,handler,shortcut=None):
        action=QAction(name,self); action.triggered.connect(handler)
        if shortcut: action.setShortcut(shortcut)
        menu.addAction(action); return action

    def _session_log(self,directory):
        log=SessionLog(directory,max_bytes=self.app_settings['log_file_size_mb']*1024*1024,
                          retention_days=self.app_settings['log_retention_days'])
        from hud_visual_state import HudEventLog
        return HudEventLog(IssueLog(log,self.issue_collector,self.issue_context,self.root),self.hud.dispatch_event)

    def issue_context(self):
        config=getattr(self,'priority_config',None)
        if getattr(self,'priority_active',False) and config:return {'class':config[0],'plan':config[1]}
        selected=getattr(self,'selected',None)
        return {'class':getattr(self,'current_class',None),'plan':selected[2] if selected else None}

    def update_issue_count(self):
        # 1 秒定时器驱动；签名不变时不重复 setText/setToolTip，避免无谓重绘（PER-04）。
        count,total=self.issue_collector.counts()
        label='问题库写入异常' if self.issue_collector.error else f'问题 {count}（{total}次）'
        tooltip=self.issue_collector.error or '集中查看分类、次数、关联请求及日志；不改变派发保护'
        signature=(label,tooltip)
        if signature==getattr(self,'_last_issue_count_signature',None):return
        self._last_issue_count_signature=signature
        self.issue_button.setText(label); self.issue_button.setToolTip(tooltip)

    def show_issues(self):
        from .issue_window import IssueWindow
        IssueWindow(self.issue_collector,self.export_diagnostics,self,review=self.review_unconfirmed_inputs).exec()

    def settle_rejected_interface(self,run,log,request_id,source):
        if (run.input_outcome!='INTERFACE_REJECTED_BEFORE_NATIVE_CALL'
                or run.input_outcome_persisted is not True or run.persistence_failure):return False
        if not log or not log.write(source+'_attempt_rejected_not_sent',request_id=request_id,
                spellID=run.attempted_spell_id,reason=run.input_reason,input_call_started=True,native_call_started=False):return False
        try:cleared=self.maintenance_journal.resolve_rejected_before_native(request_id,run.input_reason)
        except Exception:cleared=False
        if not cleared:return False
        self.issue_collector.mark_resolved(request_id)
        run.attempted=False;run.phase='ARMED';run.reason='原生发送前拒绝；按配置问题处理，不计系统失败'
        return True

    def defer_accepted_attempt(self,run,log,request_id,source,reason):
        if (run.input_outcome!='INTERFACE_ACCEPTED_GAME_PENDING' or run.input_outcome_persisted is not True
                or run.persistence_failure or not log):return False
        receipt=self.maintenance_receipt if source=='maintenance' else self.priority_receipt
        evidence=receipt.diagnostic_fields()
        if not log.write(source+'_attempt_unconfirmed',request_id=request_id,spellID=run.attempted_spell_id,
                reason=str(reason),input_outcome=run.input_outcome,input_call_started=True,
                **evidence,note='回执未知独立保留，不计成功、不推进；所有技能按实时条件重新评估，旧结果仍未知'):return False
        try:return self.maintenance_journal.defer_unconfirmed(request_id,reason,evidence)
        except Exception:return False

    def _auto_defer_stale_pending(self):
        """实验口径（全部自动继续）：非运行态残留的未知输入独立留证、释放全局锁。

        原版 TEK 发出输入即算完成，不等待游戏回执；实验版只在“运行中”用精确
        回执跟踪单次尝试。一旦离开运行态（脱战/手动暂停/停止/进程遗留），账本
        里的 INPUT_UNKNOWN 若继续占用全局锁，下次启动就会被“待人工核查”永久挡住。
        这里在确认非运行态后把这类记录转为 UNCONFIRMED 独立留证：不认定成功、
        不推进策略、也不要求人工解锁；运行中的回执等待不受影响，仍按精确回执结清。
        """
        if self.app_settings.get('continue_dispatch_on_problem', True) is not True:
            return False
        if self.priority_active or self.maintenance_active:
            return False
        snapshot=self.maintenance_journal.snapshot()
        if snapshot.get('state') not in ('INPUT_UNKNOWN','INPUT_CALLING'):
            return False
        request=snapshot.get('request_id')
        if not isinstance(request,str) or not request:
            return False
        # 外层已确认派发处于非运行态（priority_active / maintenance_active 均为假）。
        # 此时在途尝试即使仍是 LOCKED，也不会再有回执匹配代码处理它
        # （wait_or_retry_unconfirmed_dispatch 以 priority_active 为前提），
        # 若继续当“在途”跳过，记录会永久卡在 INPUT_UNKNOWN 锁住门禁并弹人工核查横幅。
        # 因此非运行态一律自动留证释放：不认定成功、不推进策略、不要求人工。
        reason='实验口径：非运行态未知输入自动留证；不认定成功、不要求人工解锁'
        evidence={'basis':'AUTO_DEFER_NONRUNNING','snapshot':snapshot}
        try: deferred=self.maintenance_journal.defer_unconfirmed(request,reason,evidence)
        except Exception: deferred=False
        if deferred and self.priority_audit:
            self.priority_audit.write('pending_lock_auto_deferred',request_id=request,
                spellID=snapshot.get('spellID'),reason=reason)
        return deferred

    def _reconcile_deferred_receipts(self):
        """启动时用已有审计日志回填已能判定的公开回执，不再要求人工核查。

        只消费公开终态事件里的精确回执；日志中没有终态的记录保持独立留证，
        不推断成功、不推进策略，也不占用全局在途槽。
        """
        if self.app_settings.get('continue_dispatch_on_problem',True) is not True:return 0
        settled={}
        for folder in ('priority-audit','maintenance-audit'):
            try:paths=sorted((self.root/folder).glob('*.jsonl'))
            except OSError:continue
            for path in paths:
                try:text=path.read_text(encoding='utf-8')
                except (OSError,UnicodeError):continue
                for line in text.splitlines():
                    try:event=json.loads(line)
                    except (ValueError,TypeError):continue
                    if not str(event.get('event','')).endswith('_attempt_resolved'):continue
                    request=event.get('request_id');outcome=event.get('outcome');receipt=event.get('receipt')
                    if (isinstance(request,str) and request and isinstance(receipt,dict)
                            and outcome in ('SUCCEEDED','FAILED','NO_START_TIMEOUT')):
                        settled.setdefault(request,(outcome,receipt))
        # 只读取一次待结清集合再内存查找，避免对每条历史记录重读整个账本
        # （审计日志可能积累上万条，逐条 has_deferred 会让启动阻塞近 20 秒）。
        unconfirmed=getattr(self.maintenance_journal,'unconfirmed',None)
        deferred_ids=None
        if callable(unconfirmed):
            try:
                deferred_ids={r.get('request_id') for r in unconfirmed()
                              if isinstance(r,dict) and isinstance(r.get('request_id'),str)}
            except (ValueError,OSError,TypeError):
                deferred_ids=set()
        resolved=0
        for request,(outcome,receipt) in settled.items():
            # 无批量接口时（例如最小账本桩）回退到逐条判断；真实账本走上面的集合。
            if deferred_ids is not None:
                if request not in deferred_ids: continue
            elif not self.maintenance_journal.has_deferred(request):
                continue
            try:
                if self.maintenance_journal.resolve_deferred(request,outcome,receipt):
                    resolved+=1
            except Exception:
                pass
        return resolved

    def collect_legacy_unknown(self):
        snapshot=self.maintenance_journal.snapshot()
        if snapshot.get('state')!='INPUT_UNKNOWN' or snapshot.get('input_outcome')!='INTERFACE_ACCEPTED_GAME_PENDING':return
        lease=MaintenanceLease()
        if not lease.acquire():return
        try:
            request=snapshot.get('request_id');log=self._session_log(self.root/'priority-audit')
            reason='升级后保留旧未确认尝试；不占用全局运行槽，不认定成功'
            if log.write('priority_attempt_unconfirmed',request_id=request,spellID=snapshot.get('spellID'),reason=reason):
                self.maintenance_journal.defer_unconfirmed(request,reason,{'basis':'PERSISTED_ACCEPTED_INPUT_FROM_PREVIOUS_RUN'})
        except (OSError,ValueError,TypeError):
            self.issue_collector.ingest({'event':'review_persistence_error','reason':'旧未知记录转存失败；原保护保留'})
        finally:lease.close()

    def review_unconfirmed_inputs(self):
        try:records=self.maintenance_journal.unconfirmed()
        except ValueError:
            QMessageBox.warning(self,'记录不可读取','未确认输入记录损坏，保留系统保护');return
        if not records:
            QMessageBox.information(self,'未确认输入','没有独立待核查记录');return
        choices=[str(r['spellID'])+' · '+r['request_id'] for r in records]
        choice,ok=QInputDialog.getItem(self,'诊断留证记录','这些记录仅用于诊断，不影响派发也不要求人工处理；可选择标注已阅',choices,0,False)
        if not ok:return
        record=records[choices.index(choice)]
        if QMessageBox.question(self,'标注已阅','确认将该诊断记录标注为已阅？不改变运行资格，也不认定旧结果成功。')!=QMessageBox.StandardButton.Yes:return
        log=self._session_log(self.root/'priority-audit')
        if not log.write('unconfirmed_input_reviewed',request_id=record['request_id'],spellID=record['spellID']):return
        try:acknowledged=self.maintenance_journal.acknowledge_unconfirmed(record['request_id'])
        except (OSError,ValueError):acknowledged=False
        if not acknowledged:
            QMessageBox.warning(self,'核查保存失败','核查标注未保存，原记录保留')
        self.update_issue_count()

    def open_log_directory(self):
        directory=self.root/'logs'; directory.mkdir(parents=True,exist_ok=True)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory))):
            self.statusBar().showMessage('无法打开日志目录：'+str(directory),8000)

    def export_diagnostics(self):
        directory=self.root/'diagnostics'; directory.mkdir(parents=True,exist_ok=True)
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
        path,_=QFileDialog.getSaveFileName(self,'导出TEK Next诊断包',str(directory/f'tek-next-diagnostics-{stamp}.zip'),'ZIP 压缩包 (*.zip)')
        if not path: return
        try:
            destination,manifest=export_diagnostic_bundle(self.root,self.app_settings,
                runtime_diagnostic_snapshot(self),path)
            self.statusBar().showMessage(f'诊断包已生成：{destination.name}；包含 {len(manifest["日志文件"])} 份日志，未包含截图及策略工作区',10000)
        except (OSError,ValueError,TypeError,RuntimeError) as exc:
            QMessageBox.warning(self,'诊断包生成失败',type(exc).__name__+'：'+str(exc))

    def clear_expired_logs(self):
        retention=self.app_settings['log_retention_days']
        expired=expired_log_paths(self.root,retention)
        if not expired:
            self.statusBar().showMessage(f'没有超过 {retention} 天保留期的运行日志',8000); return
        answer=QMessageBox.question(self,'清理过期运行日志',
            f'将删除 {len(expired)} 个TEK Next实验日志文件（保留最近 {retention} 天）。截图、策略工作区及其他文件不会删除。继续吗？',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes: return
        removed,errors=cleanup_old_logs(self.root,retention)
        self.statusBar().showMessage(f'已清理 {len(removed)} 个过期日志；失败 {len(errors)} 个',10000)

    def bring_to_front(self):
        # 与托盘 restore 一致：恢复最小化、提升层级、请求激活；不改变运行意图或派发状态。
        self.showNormal();self.raise_();self.activateWindow()

    def show_software_settings(self):
        runtime=runtime_diagnostic_snapshot(self)
        dialog=SoftwareSettingsDialog(self.app_settings,runtime,
            game_root=self.game_root,manifest_path=self.settings.value('assets/manifest',''),hud=self.hud,
            open_logs=self.open_log_directory,export_diagnostics=self.export_diagnostics,
            clear_logs=self.clear_expired_logs,parent=self)
        if dialog.exec()!=dialog.DialogCode.Accepted: return
        old_backend=self.app_settings.get('capture_backend')
        try:
            self.app_settings=self.app_settings_store.save(dialog.values())
        except OSError as exc:
            QMessageBox.warning(self,'设置保存失败',type(exc).__name__+'：'+str(exc)); return
        self.timer.setInterval(self.app_settings['poll_interval_ms'])
        if getattr(self,'cast_tail',None) is not None:
            self.cast_tail.set_lead(self.app_settings['predispatch_lead'])
        if self.observer:
            self.observer.capture_backend=self.app_settings['capture_backend']
            self.observer.log_max_bytes=self.app_settings['log_file_size_mb']*1024*1024
            self.observer.log_retention_days=self.app_settings['log_retention_days']
        self.hud.set_mode(dialog.hud_mode.currentData())
        self.settings.setValue('hud/mode',self.hud.display_mode)
        self.settings.setValue('hud/preview',dialog.hud_preview.isChecked())
        self.hud_controller.apply_dialog(dialog)
        self.hud.set_scale(int(dialog.hud_scale.currentData())/100)
        self.settings.setValue('hud/mode',self.hud.display_mode); self.settings.setValue('hud/position',self.hud.pos()); self.settings.setValue('hud/mini',self.hud.mini)
        self.settings.setValue('hud/locked',self.hud.locked); self.settings.setValue('hud/scale',self.hud.scale); self.settings.sync()
        note='工作台刷新设置已立即应用；预派发提前量 '+format(self.cast_tail.lead,'.1f')+' 秒已生效。'
        if old_backend!=self.app_settings['capture_backend']:
            note+='采集后端在下次观察启动时生效。'
        note+='自动观察开关在下次启动工作台时生效；日志设置作用于新日志段。'
        self.statusBar().showMessage(note,10000)

    @staticmethod
    def _read_loop_mode(data):
        if not isinstance(data,dict): return 'none'
        mode=data.get('loopMode')
        if mode in ListLoopRun.MODES: return mode
        return 'normal' if data.get('loop') is True else 'none'

    def _sync_loop_mode(self):
        if not hasattr(self,'sequence_loop'): return
        data=self.workspace.data if isinstance(self.workspace.data,dict) else {}
        mode=self._read_loop_mode(data)
        blocked=self.sequence_loop.blockSignals(True)
        self.sequence_loop.setCurrentIndex(self.sequence_loop.findData(mode))
        self.sequence_loop.blockSignals(blocked)
        self.sequence_loop.setEnabled(bool(self.selected and self.selected[0]=='列表循环'))

    def update_loop_mode(self,index):
        if index<0 or not isinstance(self.workspace.data,dict): return
        mode=self.sequence_loop.currentData()
        if mode not in ListLoopRun.MODES or self._read_loop_mode(self.workspace.data)==mode: return
        if self.dispatch_kind=='sequence' and self.priority_active: self.stop_priority('列表循环方式已修改')
        self.checkpoint()
        self.workspace.data['loopMode']=mode
        self.workspace.data['loop']=mode!='none'
        self.statusBar().showMessage('列表循环方式已修改，草稿未保存',5000)

    def _build(self):
        # 菜单项名称、handler 与快捷键全部保留；仅按用途分组并把保存提到首组。
        file=self.menuBar().addMenu('文件')
        self._action(file,'保存 Qt 工作区',self.save,'Ctrl+S'); self._action(file,'放弃未保存修改',self.discard)
        file.addSeparator()
        self._action(file,'导入 Tk 工作区',self.import_workspace); self._action(file,'从游戏目录发现并导入 TEF_DB',self.import_original); self._action(file,'导入原版 TEF 配置…',self.import_tef); self._action(file,'设置游戏目录',self.choose_game_root)
        file.addSeparator()
        self._action(file,'导入方案包',self.import_pack); self._action(file,'导出全部方案',self.export_pack); self._action(file,'导出当前方案',self.export_one)
        self._action(file,'导入分享码',self.import_share); self._action(file,'导出当前方案分享码',self.export_share_plan); self._action(file,'导出当前策略分享码',self.export_share_policy); self._action(file,'导出当前职业分享码',self.export_share_bundle)
        file.addSeparator()
        self._action(file,'打开日志目录',self.open_log_directory); self._action(file,'导出诊断包…',self.export_diagnostics); self._action(file,'清理过期日志…',self.clear_expired_logs)
        self._action(file,'核查并解除旧锁定…',self.clear_maintenance_lock)
        file.addSeparator()
        self._action(file,'软件设置…',self.show_software_settings)
        self._action(file,'退出Tactic Echo Console',self.request_exit)
        resources=self.menuBar().addMenu('本地资源'); self._action(resources,'查看当前 TEK 性能',self.show_desktop_performance); self._action(resources,'载入实验资源清单',self.load_assets); self._action(resources,'同步本插件法术书快照',self.sync_spellbook_snapshot)
        self._action(resources,'查看最近性能快照',self.show_performance_snapshot)
        self._action(resources,'设置 CASCConsole 工具',self.choose_casc_tool); self._action(resources,'同步缺失图标资源',self.sync_missing_resources); self._action(resources,'取消资源同步',self.cancel_resource_sync); self._action(resources,'转换本地 BLP',self.convert_asset)
        self._action(resources,'图标资源自检',self.show_icon_health)
        edit=self.menuBar().addMenu('编辑'); self._action(edit,'撤销',self.undo,'Ctrl+Z'); self._action(edit,'重做',self.redo,'Ctrl+Y')
        self.hud=ObservationHud(); view=self.menuBar().addMenu('观察 HUD')
        show=self._action(view,'启用 / 隐藏游戏HUD',self.toggle_hud_visible)
        self.observe_action=self._action(view,'启动公开状态观察',self.toggle_observation)
        mini=QAction('简洁版（仅显示当前派发）',self); self.hud_mini=mini; mini.setCheckable(True); mini.toggled.connect(self.hud.set_mini); view.addAction(mini)
        # 删除永久隐藏的死项；hud_mini 属性保留，避免逻辑引用失效。
        for label,mode in (('标准图标HUD','standard'),('简略图标HUD','mini'),('最小图标HUD','minimal')):
            action=QAction(label,self); action.triggered.connect(lambda checked=False,m=mode:self.hud.set_mode(m)); view.addAction(action)
        lock=QAction('锁定HUD位置',self); self.hud_lock=lock; lock.setCheckable(True); lock.toggled.connect(self.hud.set_locked); view.addAction(lock)
        scale_menu=view.addMenu('HUD 缩放')
        for percent in (50,75,100,125,150,175,200):
            action=QAction(str(percent)+'%',self); action.triggered.connect(lambda checked=False,value=percent:self.hud.set_scale(value/100)); scale_menu.addAction(action)
        diagnostic=QAction('显示连接诊断',self); diagnostic.setCheckable(True); view.addAction(diagnostic)
        self.diag=QDockWidget('观察与输入保护诊断',self); self.diag.setObjectName('qtObservationDiagnostics'); diag_panel=QWidget(); diag_layout=QVBoxLayout(diag_panel); diag_layout.setContentsMargins(6,6,6,6)
        protection_bar=QHBoxLayout(); self.protection_start=QPushButton('启动半自动输入监控'); self.protection_start.clicked.connect(self.start_protection); protection_bar.addWidget(self.protection_start)
        self.protection_stop=QPushButton('停止监控'); self.protection_stop.clicked.connect(self.stop_protection); protection_bar.addWidget(self.protection_stop)
        self.protection_label=QLabel('半自动输入监控：未启动'); self.protection_label.setObjectName('diagStatus'); self.protection_label.setWordWrap(True); protection_bar.addWidget(self.protection_label); diag_layout.addLayout(protection_bar)
        maintenance_bar=QHBoxLayout(); self.maintenance_start=QPushButton('启动持续增益维护'); self.maintenance_start.clicked.connect(self.arm_maintenance); maintenance_bar.addWidget(self.maintenance_start)
        self.maintenance_stop=QPushButton('停止增益实验'); self.maintenance_stop.clicked.connect(self.stop_maintenance); maintenance_bar.addWidget(self.maintenance_stop)
        self.maintenance_status=QLabel('增益实验：已停止'); self.maintenance_status.setObjectName('diagStatus'); self.maintenance_status.setWordWrap(True); maintenance_bar.addWidget(self.maintenance_status,1); diag_layout.addLayout(maintenance_bar)
        self.maintenance_diagnostic=QPlainTextEdit(); self.maintenance_diagnostic.setReadOnly(True); self.maintenance_diagnostic.setMaximumHeight(130); self.maintenance_diagnostic.setPlaceholderText('增益维护逐项诊断将在收到有效公开帧后显示。'); diag_layout.addWidget(self.maintenance_diagnostic)
        priority_bar=QHBoxLayout(); self.priority_start=QPushButton('启动优先级派发'); self.priority_start.clicked.connect(self.arm_priority_once); priority_bar.addWidget(self.priority_start)
        self.priority_stop=QPushButton('停止优先级派发'); self.priority_stop.clicked.connect(lambda: self.stop_priority('手动停止')); priority_bar.addWidget(self.priority_stop)
        self.priority_status=QLabel('优先级派发：已停止'); self.priority_status.setObjectName('diagStatus'); self.priority_status.setWordWrap(True); priority_bar.addWidget(self.priority_status,1); diag_layout.addLayout(priority_bar)
        sequence_bar=QHBoxLayout(); self.sequence_start=QPushButton('启动列表循环派发'); self.sequence_start.clicked.connect(self.arm_sequence); sequence_bar.addWidget(self.sequence_start)
        self.sequence_stop=QPushButton('停止列表循环'); self.sequence_stop.clicked.connect(lambda: self.stop_priority('手动停止')); sequence_bar.addWidget(self.sequence_stop)
        sequence_bar.addWidget(QLabel('循环方式'))
        self.sequence_loop=QComboBox()
        for label,value in (('不循环','none'),('普通循环','normal'),('切目标重置（需目标代次）','target'),('脱战重置','combat')): self.sequence_loop.addItem(label,value)
        self.sequence_loop.currentIndexChanged.connect(self.update_loop_mode); sequence_bar.addWidget(self.sequence_loop)
        self.sequence_status=QLabel('列表循环派发：已停止'); self.sequence_status.setObjectName('diagStatus'); self.sequence_status.setWordWrap(True); sequence_bar.addWidget(self.sequence_status,1); diag_layout.addLayout(sequence_bar)
        self.diag_text=QPlainTextEdit(); self.diag_text.setReadOnly(True); diag_layout.addWidget(self.diag_text)
        # 【临时探针·验证后删除】奥冲四格层数观察，仅显示与日志，不参与求值。
        self.arcane_stack_probe_label=QLabel('探针｜奥冲四格：等待有效观察帧'); self.arcane_stack_probe_label.setWordWrap(True)
        diag_layout.addWidget(self.arcane_stack_probe_label)
        self.diag.setWidget(diag_panel)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,self.diag); self.diag.hide(); diagnostic.toggled.connect(self.diag.setVisible); self.diag.visibilityChanged.connect(diagnostic.setChecked)
        # 顶部改为两行：第一行主次操作，第二行三个状态胶囊。
        # 仅为布局与样式调整：state/dispatch_state/dispatch_readiness 的文案与 setText 调用完全不变。
        base=QWidget(); layout=QVBoxLayout(base); top=QHBoxLayout(); self.title=QLabel('Tactic Echo Console'); self.title.setObjectName('heading'); top.addWidget(self.title)
        self.dispatch_toggle=QPushButton('启动当前方案'); self.dispatch_toggle.setObjectName('dispatchToggle'); self.dispatch_toggle.setCheckable(True)
        self.dispatch_toggle.setToolTip('启动或暂停当前选中的优先级推荐或列表循环。暂停会保留运行进度。')
        self.dispatch_toggle.toggled.connect(self.toggle_dispatch); top.addWidget(self.dispatch_toggle)
        # 运行模式紧随派发按钮：游戏端门禁已旁路，何时开始/暂停全部由本机模式决定。
        self.dispatch_mode_combo=QComboBox(); self.dispatch_mode_combo.setObjectName('dispatchMode')
        self.dispatch_mode_combo.blockSignals(True)
        for label,value in ((MODE_LABELS[mode],mode) for mode in DISPATCH_MODES):
            self.dispatch_mode_combo.addItem(label,value)
        self.dispatch_mode_combo.setToolTip('自动启停：进战斗自动开始、脱战暂停；半自动：需真实按住触发键；手动：点派发按钮启停；停止：不发起派发。')
        self.dispatch_mode_combo.currentIndexChanged.connect(self.set_dispatch_mode)
        self.dispatch_mode_combo.blockSignals(False)
        top.addWidget(self.dispatch_mode_combo)
        self.maintenance_priority_check=QCheckBox('增益优先于APL')
        self.maintenance_priority_check.setToolTip('勾选后，运行优先级APL或列表循环时先评估当前职业已启用的增益维护：有明确可用增益先插入一次增益尝试，增益未知或无需维护时继续APL；已发出的APL输入先等回执结清，不中途打断。')
        self.maintenance_priority_check.blockSignals(True)
        self.maintenance_priority_check.setChecked(bool(self.app_settings.get('maintenance_priority_over_apl',False)))
        self.maintenance_priority_check.blockSignals(False)
        self.maintenance_priority_check.toggled.connect(self.set_maintenance_priority_enabled)
        top.addWidget(self.maintenance_priority_check)
        self.semi_key_combo=QComboBox(); self.semi_key_combo.setObjectName('dispatchSemiKey')
        self.semi_key_combo.blockSignals(True)
        self.semi_key_combo.addItem('半自动键：未设置',None)
        for key in SemiAutoTrigger.KEYS: self.semi_key_combo.addItem('半自动键：'+key,key)
        self.semi_key_combo.setEnabled(False)
        self.semi_key_combo.setToolTip('仅半自动模式可用；只接受真人实体按键，注入按键不算授权。')
        self.semi_key_combo.currentIndexChanged.connect(self.set_dispatch_semi_key)
        self.semi_key_combo.blockSignals(False)
        top.addWidget(self.semi_key_combo)
        self.dispatch_stop_button=QPushButton('结束运行'); self.dispatch_stop_button.clicked.connect(self.stop_current_dispatch); top.addWidget(self.dispatch_stop_button)
        self.dispatch_reset_button=QPushButton('重置进度'); self.dispatch_reset_button.clicked.connect(self.reset_dispatch_progress); top.addWidget(self.dispatch_reset_button)
        top.addStretch()
        self.issue_button=QPushButton('问题 0');self.issue_button.clicked.connect(self.show_issues);top.addWidget(self.issue_button)
        save=QPushButton('保存工作区'); save.setObjectName('secondary'); save.clicked.connect(self.save); top.addWidget(save); layout.addLayout(top)
        # 单行状态条：三个短胶囊同排固定高，完整说明保留在 tooltip，长文案不撑高状态区。
        status_row=QHBoxLayout(); status_row.setSpacing(SPACE_SM)
        self.dispatch_state=QLabel('工作台：未启动'); self.dispatch_state.setObjectName('stateChip'); self.dispatch_state.setFixedHeight(26); status_row.addWidget(self.dispatch_state)
        self.state=QLabel('等待观察'); self.state.setObjectName('stateChip'); self.state.setToolTip('等待观察'); self.state.setFixedHeight(26); status_row.addWidget(self.state)
        self.dispatch_readiness=QLabel('等待方案'); self.dispatch_readiness.setObjectName('dispatchReadiness'); self.dispatch_readiness.setFixedHeight(26); status_row.addWidget(self.dispatch_readiness)
        status_row.addStretch(1); layout.addLayout(status_row)
        self.pending_lock_banner=QWidget(); self.pending_lock_banner.setObjectName('pendingLockBanner')
        self.pending_lock_banner.setStyleSheet('QWidget#pendingLockBanner { border: 1px solid #c79b3b; background: #fff5d9; }')
        lock_layout=QHBoxLayout(self.pending_lock_banner); lock_layout.setContentsMargins(8,5,8,5)
        self.pending_lock_label=QLabel('存在待核查输入尝试。'); self.pending_lock_label.setWordWrap(True); lock_layout.addWidget(self.pending_lock_label,1)
        self.pending_lock_action=QPushButton('核查并解除旧锁定…'); self.pending_lock_action.setToolTip('先检查游戏状态、实验日志并确认相关按键已释放；确认后才会清除待处理锁，不推断旧施法成功。')
        self.pending_lock_action.clicked.connect(self.clear_maintenance_lock); lock_layout.addWidget(self.pending_lock_action)
        self.pending_lock_banner.hide(); layout.addWidget(self.pending_lock_banner)
        split=QSplitter(); self.split=split; layout.addWidget(split,1); self.setCentralWidget(base)
        left=QWidget(); lv=QVBoxLayout(left); lv.addWidget(QLabel('浏览职业')); self.class_box=QComboBox(); self.class_box.addItem('自动','自动'); self.class_box.addItem('全部','全部')
        for key in CLASSES.values(): self.class_box.addItem(class_label(key),key)
        self.class_box.currentIndexChanged.connect(self.change_class); lv.addWidget(self.class_box)
        lv.addWidget(QLabel('方案')); self.plan_model=QStandardItemModel(self); self.plan_tree=QTreeView(); self.plan_tree.setModel(self.plan_model); self.plan_tree.setHeaderHidden(True); self.plan_tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        # 方案树是平铺列表（所有方案都挂在根下、无子层级）：取消默认 20px 缩进与展开箭头占位，
        # 让状态符号与方案名贴左顶格，与技能库/技能表一致，不浪费窄侧栏的横向空间。
        self.plan_tree.setIndentation(0); self.plan_tree.setRootIsDecorated(False)
        self.plan_tree.selectionModel().currentChanged.connect(self.select_plan); lv.addWidget(self.plan_tree,2)
        lv.addWidget(QLabel('技能与资源库')); self.library_source=QComboBox()
        for label,value in (('全部','全部'),('本角色法术书','spellbook'),('动作栏技能','actionbar_spell'),('宏','macro'),('物品','item'),('光环观察配置','aura'),('CDM 目录','cdm'),('方案引用','plan')): self.library_source.addItem(label,value)
        # 默认展示动作栏技能；在连接信号前设置，避免初始化时对空模型触发刷新。
        self.library_source.setCurrentIndex(self.library_source.findData('actionbar_spell'))
        self.library_source.currentIndexChanged.connect(lambda _index:self.refresh_library()); lv.addWidget(self.library_source)
        self.library_status=QLabel('法术书快照：未同步（重载游戏后可同步）'); self.library_status.setWordWrap(True); lv.addWidget(self.library_status)
        self.search=QLineEdit(); self.search.setPlaceholderText('搜索名称或精确 ID'); lv.addWidget(self.search)
        self.library_model=QStandardItemModel(self); self.proxy=QSortFilterProxyModel(self); self.proxy.setSourceModel(self.library_model); self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.library=QTreeView(); self.library.setHeaderHidden(True); self.library.setModel(self.proxy); self.library.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.library.doubleClicked.connect(self.add_library_skill)
        # 技能库是平铺列表：取消首列缩进与展开箭头占位，让图标和名称顶格对齐。
        self.library.setIndentation(0); self.library.setRootIsDecorated(False); lv.addWidget(self.library,2); split.addWidget(left)
        middle=QWidget(); mv=QVBoxLayout(middle); self.plan_title=QLabel('请选择方案'); self.plan_title.setObjectName('section'); mv.addWidget(self.plan_title)
        self.row_model=QStandardItemModel(self); self.row_model.setHorizontalHeaderLabels(['技能 / 技能组','按键','状态','策略'])
        self.rows=DragTree(self.reorder_path); self.rows.setModel(self.row_model); self.rows.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.rows.selectionModel().currentChanged.connect(self.select_row)
        # 技能表首列顶格：取消缩进让图标贴左。层级不能靠缩进表达，改由 append_row 的
        # 组标识/序号前缀 + 字重 + 颜色三通道呈现（见 UI 标准第十节技能组父项要求）。
        # 双击状态列切换启用/停用。
        self.rows.setIndentation(0); self.rows.doubleClicked.connect(self.toggle_row_enabled); mv.addWidget(self.rows)
        self.shortcuts=[]
        for sequence,callback in (('Ctrl+D',self.copy_row),('Delete',self.delete_row)):
            shortcut=QShortcut(QKeySequence(sequence),self.rows); shortcut.setContext(Qt.ShortcutContext.WidgetShortcut); shortcut.activated.connect(callback); self.shortcuts.append(shortcut)
        def _justified_bar(label,specs):
            """两端对齐工具条：标签固定宽，按钮拉伸填满整行，行尾不留白。

            显示文案精简，完整语义进 tooltip（危险按钮仍用红色描边）；
            stretch = 固定基线 + 文字像素宽：基线稀释长短文案的宽度差，
            同一行按钮宽度更和谐（长按钮略宽、短按钮不显局促），首末贴边。
            """
            bar=QHBoxLayout(); bar.setSpacing(SPACE_XS); bar.setContentsMargins(0,0,0,0)
            if label:
                tag=QLabel(label); tag.setObjectName('muted'); tag.setFixedWidth(34)
                tag.setAlignment(Qt.AlignmentFlag.AlignVCenter); bar.addWidget(tag)
            metrics=self.fontMetrics()
            base_weight=140
            for display,full,callback,style in specs:
                button=QPushButton(display); button.clicked.connect(callback)
                button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
                button.setMinimumWidth(button.minimumSizeHint().width())
                button.setToolTip(full)
                button.setProperty('zone','middle')
                if style: button.setObjectName(style)
                bar.addWidget(button,base_weight+max(1,metrics.horizontalAdvance(display)))
            return bar
        # 方案 / 技能各一行：文案精简，完整语义进 tooltip。
        mv.addLayout(_justified_bar('方案',(
            ('重命名','重命名方案',self.rename_plan,''),
            ('启用/停用','启用 / 停用方案',self.toggle_plan,''),
            ('选用','设为选用方案；设为选用时会同时启用该方案；仅作用于草稿，保存后生效。',self.select_active_plan,'primary'),
            ('复制方案','复制到其他方案',self.copy_plan,''),
            ('清空','清空方案',self.clear_plan,'danger-outline'))))
        mv.addLayout(_justified_bar('技能',(
            ('添加 ID','添加技能 ID',self.add_id,''),
            ('新建组','以选中技能新建组',self.add_group,''),
            ('复制','复制技能',self.copy_row,''),
            ('删除','删除技能',self.delete_row,'danger-outline'),
            ('上移','上移',lambda:self.move_row(-1),''),
            ('下移','下移',lambda:self.move_row(1),''),
            ('校准等级','按动作栏校准等级；以技能名为锚点，把方案里旧技能ID替换为动作栏当前已学等级；仅改spellID，保留策略与观察ID，可在保存前撤销。',self.calibrate_plan_bar_ranks,''))))
        self.rows.header().setStretchLastSection(True); split.addWidget(middle)
        right=QScrollArea(); right.setWidgetResizable(True); right.setFrameShape(QScrollArea.Shape.NoFrame)
        # 策略属性表单折叠到「高级设置」内按需展开，右侧常驻只保留选中条目提示与策略条件树。
        inspector=QWidget(); rv=QVBoxLayout(inspector); self.row_title=QLabel('请选择条目'); self.row_title.setObjectName('section'); self.row_title.setWordWrap(True); rv.addWidget(self.row_title)
        form=QFormLayout(); self.enabled=QCheckBox(); self.enabled.toggled.connect(lambda v:self.update_field('enabled',v))
        self.repeat=QSpinBox(); self.repeat.setRange(1,99); self.repeat.editingFinished.connect(lambda:self.update_field('repeatCount',self.repeat.value()))
        self.repeat_label=QLabel('固定序列／技能组步骤次数')
        self.skip=QCheckBox(); self.skip.setToolTip('仅用于固定列表／技能组步骤。APL 优先级条目会自动继续检查下一条合格技能。'); self.skip.toggled.connect(lambda v:self.update_field('skipUnavailable',v))
        self.target=QComboBox(); self.target.addItems(['自动','自身','友方','敌方','地面']); self.target.currentIndexChanged.connect(lambda i:self.update_field('targetMode',('auto','self','friendly','enemy','ground')[i]))
        self.trigger=QComboBox(); self.trigger.addItems(['持续推荐','条件重触发','每目标','每战斗']); self.trigger.currentIndexChanged.connect(lambda i:self.update_field('trigger',('continuous','edge','target','combat')[i]))
        self.cd=QDoubleSpinBox(); self.cd.setRange(0,86400); self.cd.setDecimals(2); self.cd.setSuffix(' 秒'); self.cd.editingFinished.connect(self.commit_cd)
        self.group_name=QLineEdit(); self.group_name.editingFinished.connect(lambda:self.update_group('name',self.group_name.text()))
        self.group_rounds=QSpinBox(); self.group_rounds.setRange(1,99); self.group_rounds.editingFinished.connect(lambda:self.update_group('rounds',self.group_rounds.value()))
        self.scope=QComboBox(); self.scope.addItem('本条目额度','entry'); self.scope.addItem('按技能共享额度','spell'); self.scope.currentIndexChanged.connect(lambda i:self.update_field('scope',self.scope.currentData()))
        self.preempt=QCheckBox('允许抢占当前施法'); self.preempt.setToolTip('公开停止宏唯一绑定与精确读条身份时，按原版语义中止当前施法并重新求值。'); self.preempt.toggled.connect(lambda v:self.update_field('preempt',v))
        self.preempt_channel=QCheckBox('允许抢占引导'); self.preempt_channel.setToolTip('需同时开启抢占当前施法；引导精确起止公开时允许末跳截断风险内的抢占。'); self.preempt_channel.toggled.connect(lambda v:self.update_field('preemptChannel',v))
        self.emergency=QCheckBox('紧急规则'); self.emergency.setToolTip('紧急规则启用后由生命周期链消费；需公开数据方可形成候选。'); self.emergency.toggled.connect(lambda v:self.update_field('emergency',v))
        self.after=QComboBox(); self.after.addItem('结束后继续原技能组','resume'); self.after.addItem('结束后退出技能组','exit'); self.after.setToolTip('结束后退出技能组已按原版语义支持。'); self.after.currentIndexChanged.connect(lambda i:self.update_field('after',self.after.currentData()))
        self.group_exit=QComboBox(); self.group_exit.addItem('组完成后继续后续技能','next'); self.group_exit.addItem('组完成后停止','stop'); self.group_exit.currentIndexChanged.connect(lambda i:self.update_group('exit',self.group_exit.currentData()))
        self.group_maintain=QCheckBox('条件变化后继续维护技能组'); self.group_maintain.toggled.connect(lambda v:self.update_group('maintain',v))
        self.adopt_cast=QCheckBox('当前施法计作技能组首步'); self.adopt_cast.toggled.connect(lambda v:self.update_group('adoptCurrentCast',v))
        form.addRow('启用',self.enabled); form.addRow(self.repeat_label,self.repeat); form.addRow('固定序列不可用跳过',self.skip); form.addRow('目标方式',self.target); form.addRow('触发方式',self.trigger); form.addRow('人工内置 CD',self.cd)
        self.skill_form=form
        form.addRow('技能组名称',self.group_name); form.addRow('技能组循环次数',self.group_rounds)
        # 原「策略属性」基础表单并入「高级设置」折叠区；控件、信号、setRowVisible 语义不变，仅改变呈现层级。
        # 折叠按钮用纯文字 + checked 高亮表达展开态：省去箭头占位，窄栏不再截断成「高...置」。
        # 折叠按钮用 QPushButton（checkable）而非 QToolButton：与同行按钮走同一套
        # QSS padding/宽度口径，避免「高级设置/探测预览」比同行宽一大截。
        advanced_toggle=QPushButton('高级'); advanced_toggle.setToolTip('高级设置'); advanced_toggle.setObjectName('foldToggle'); advanced_toggle.setCheckable(True); advanced_toggle.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed); advanced_toggle.toggled.connect(lambda checked:self.advanced_area.setVisible(checked))
        self.advanced_area=QWidget(); advanced_holder=QVBoxLayout(self.advanced_area); advanced_holder.setContentsMargins(0,0,0,0); advanced_holder.addLayout(form)
        advanced_layout=QFormLayout(); advanced_layout.setContentsMargins(8,2,8,2); advanced_holder.addLayout(advanced_layout)
        advanced_layout.addRow('使用额度范围',self.scope); advanced_layout.addRow(self.preempt); advanced_layout.addRow(self.preempt_channel); advanced_layout.addRow(self.emergency); advanced_layout.addRow('紧急后操作',self.after); advanced_layout.addRow('技能组退出',self.group_exit); advanced_layout.addRow(self.group_maintain); advanced_layout.addRow(self.adopt_cast); self.advanced_area.setVisible(False)
        self.advanced_toggle=advanced_toggle
        # 只读诊断/预览文本较长，常驻会稀释策略属性编辑区。折叠到「探测」按钮下按需展开。
        self.diagnostic_toggle=QPushButton('探测'); self.diagnostic_toggle.setToolTip('探测预览'); self.diagnostic_toggle.setObjectName('foldToggle'); self.diagnostic_toggle.setCheckable(True)
        self.diagnostic_toggle.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.diagnostic_toggle.toggled.connect(lambda checked:self.diagnostic_area.setVisible(checked))
        self.diagnostic_area=QWidget(); diagnostic_layout=QVBoxLayout(self.diagnostic_area); diagnostic_layout.setContentsMargins(8,2,8,2)
        self.advanced_notice=QLabel('能力提示：APL／列表已接入持续、条件重触发、每目标选择周期和每战斗触发。每目标触发按公开目标选择代次记录消费周期（不是目标实体 GUID）；未知、缺失或冲突时保持阻断。可用性、资源、范围、目标关系和冷却状态未知时按约束放行但保留未知诊断；只有明确冷却中才阻断。目标方式只透传动作栏按键，不自动选目标或点地。')
        self.advanced_notice.setWordWrap(True); self.advanced_notice.setObjectName('muted'); diagnostic_layout.addWidget(self.advanced_notice)
        self.lifecycle_notice=QLabel('运行生命周期诊断：等待输入保护状态')
        self.lifecycle_notice.setWordWrap(True); self.lifecycle_notice.setObjectName('muted'); diagnostic_layout.addWidget(self.lifecycle_notice)
        self.strategy=QLabel('任一“使用”策略组满足即允许；跳过状态未知时不授权，任一“跳过”策略组满足时就跳过该技能。组内条件仍须全部满足。'); self.strategy.setWordWrap(True); diagnostic_layout.addWidget(self.strategy)
        self.qualification_diagnostic=QLabel('默认技能资格：请选择技能'); self.qualification_diagnostic.setWordWrap(True); diagnostic_layout.addWidget(self.qualification_diagnostic)
        self.strategy_preview=QLabel('策略条件预览：等待公开观察'); self.strategy_preview.setWordWrap(True); diagnostic_layout.addWidget(self.strategy_preview)
        self.diagnostic_area.setVisible(False)
        # 策略区分两张卡片：上卡是只读的条件结构，下卡是所选条件的可编辑表单。
        # 列表与详情明确分隔，避免树和表单垂直堆叠造成的大片空白与对齐混淆。
        structure_card=QFrame(); structure_card.setObjectName('panel')
        structure_layout=QVBoxLayout(structure_card); structure_layout.setContentsMargins(10,8,10,8); structure_layout.setSpacing(4)
        strategy_title=QLabel('策略条件列表'); strategy_title.setObjectName('section'); structure_layout.addWidget(strategy_title)
        self.strategy_hint=QLabel('任一“使用”组满足即生效，组内条件全部满足才算该组满足；选中条件在下方编辑。'); self.strategy_hint.setObjectName('muted'); self.strategy_hint.setWordWrap(True); structure_layout.addWidget(self.strategy_hint)
        self.strategy_empty=QLabel('该技能未添加策略条件。使用下方「使用 / 跳过 / 添加」新建。'); self.strategy_empty.setObjectName('formPlaceholder'); self.strategy_empty.setWordWrap(True); structure_layout.addWidget(self.strategy_empty)
        self.strategy_model=QStandardItemModel(self); self.strategy_tree=QTreeView(); self.strategy_tree.setModel(self.strategy_model); self.strategy_tree.setHeaderHidden(True); self.strategy_tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.strategy_tree.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed); structure_layout.addWidget(self.strategy_tree)
        rv.addWidget(structure_card)
        self.structure_card=structure_card
        edit_card=QFrame(); edit_card.setObjectName('panel')
        self.edit_card=edit_card
        edit_layout=QVBoxLayout(edit_card); edit_layout.setContentsMargins(0,0,0,0); edit_layout.setSpacing(0)
        edit_header=QLabel('编辑所选条件'); edit_header.setObjectName('section'); edit_header.setContentsMargins(10,8,10,4); edit_layout.addWidget(edit_header)
        # 编辑区沿用底部留白：控件标签在上、输入框占满卡片宽度，长来源说明折叠收起。
        self.inline_area=QScrollArea(); self.inline_area.setWidgetResizable(True); self.inline_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.inline_area.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); edit_layout.addWidget(self.inline_area)
        rv.addWidget(edit_card)
        # 剩余空间沉底：QScrollArea widgetResizable 会把 inspector 拉满视口，
        # 若没有 stretch，多余高度会被摊到某个控件上（曾把标题撑到 300+px）。
        rv.addStretch(1)
        self.strategy_tree.selectionModel().currentChanged.connect(self.select_condition)
        right.setWidget(inspector)
        # 策略编辑按钮固定在滚动区下方，滚动策略列表时始终可见。
        panel=QWidget(); pv=QVBoxLayout(panel); pv.setContentsMargins(0,0,0,0); pv.setSpacing(0); pv.addWidget(right,1)
        strategy_actions=QWidget(); strategy_actions.setObjectName('strategy_actions'); av=QVBoxLayout(strategy_actions); av.setContentsMargins(8,6,8,6); av.setSpacing(6)
        rule=QFrame(); rule.setFrameShape(QFrame.Shape.HLine); rule.setFrameShadow(QFrame.Shadow.Sunken); av.addWidget(rule)
        # 策略按钮压为「策略 / 面板」两行，文案精简、完整语义进 tooltip。
        # 用 QGridLayout 5 列：两行按钮左右边界严格对齐；「保存」跨第 4–5 列，
        # 宽度 = 两个按钮 + 中间一道间隙，右缘与上方「删除」齐平（非生硬两倍宽）。
        grid=QGridLayout(); grid.setSpacing(SPACE_XS); grid.setContentsMargins(0,0,0,0)
        tag_strategy=QLabel('策略'); tag_strategy.setObjectName('muted'); tag_strategy.setFixedWidth(30)
        tag_strategy.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        tag_panel=QLabel('面板'); tag_panel.setObjectName('muted'); tag_panel.setFixedWidth(30)
        tag_panel.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(tag_strategy,0,0); grid.addWidget(tag_panel,1,0)
        def _push(text,callback,tip='',style=''):
            button=QPushButton(text); button.clicked.connect(callback)
            button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            button.setToolTip(tip)
            button.setProperty('zone','strategy')
            if style: button.setObjectName(style)
            return button
        use_button=_push('使用',lambda:self.add_condition('use'),'使用策略')
        skip_button=_push('跳过',lambda:self.add_condition('skip'),'跳过策略')
        add_button=_push('添加',lambda:self.add_condition(None),'添加条件')
        edit_button=_push('编辑',self.edit_condition,'编辑条件')
        delete_button=_push('删除',self.delete_condition,'删除条件')
        undo_button=_push('撤销',self.undo,'撤销')
        save_button=_push('保存',self.save,'保存策略','primary')
        for col,widget in enumerate((use_button,skip_button,add_button,edit_button,delete_button),start=1):
            grid.addWidget(widget,0,col)
        for col,widget in enumerate((advanced_toggle,self.diagnostic_toggle,undo_button),start=1):
            grid.addWidget(widget,1,col)
        grid.addWidget(save_button,1,4,1,2)
        for col in range(1,6): grid.setColumnStretch(col,1)
        av.addLayout(grid)
        av.addWidget(self.advanced_area); av.addWidget(self.diagnostic_area)
        self.strategy_actions=strategy_actions; pv.addWidget(strategy_actions)
        split.addWidget(panel); split.setSizes(list(SPLIT_PANE_DEFAULT_SIZE))
        self.statusBar().showMessage('Tactic Echo Console · 公开状态观察 · 输入受前台与保护门禁约束')
        self.enable_editor(False)
        # 构造末尾即把空策略树压到最小高度：QTreeView 默认高约 190px，
        # 未选中技能时会在右栏留下一大片空白卡片。必须初始化一次。
        self._resize_strategy_tree()

    def guard(self):
        if not self.workspace.dirty: return True
        answer=QMessageBox.question(self,'未保存草稿','当前草稿未保存，是否放弃修改？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        return answer==QMessageBox.StandardButton.Yes
    def discard(self):
        if self.guard(): self.workspace.discard(); self.history.clear(); self.future.clear(); self.refresh_plans()
    def checkpoint(self):
        self.history.append(copy.deepcopy(self.workspace.data)); self.history=self.history[-50:]; self.future.clear()
        if self.selected:
            kind,cls,scene,rows=self.selected
            if kind=='列表循环': self.workspace.data['classProfiles'][cls].setdefault(scene,rows)
            elif kind=='优先级推荐': self.workspace.data['apl']['custom'][cls[:-5]].setdefault(scene,rows)
    def undo(self): self.restore(self.history,self.future)
    def redo(self): self.restore(self.future,self.history)
    def restore(self,source,dest):
        if source: dest.append(copy.deepcopy(self.workspace.data)); self.workspace.data=source.pop(); self.refresh_plans()
    def _remembered_plan(self,token):
        if not token or not self.settings: return None
        kind=self.settings.value(f'view/{token}/kind'); scene=self.settings.value(f'view/{token}/scene')
        if kind and scene: return str(kind),token+':base',str(scene)
        selected=(self.workspace.data or {}).get('selectedPlans',{}) if isinstance(self.workspace.data,dict) else {}
        if isinstance(selected,dict):
            for source,plan_kind in (('apl','优先级推荐'),('manual','列表循环')):
                chosen=selected.get(source)
                if isinstance(chosen,str): return plan_kind,token+':base',chosen
        return None
    def _remember_selected_view(self):
        if not self.selected or not self.settings: return
        kind,cls,scene,_=self.selected
        if not isinstance(cls,str) or not cls.endswith(':base'): return
        token=cls[:-5]
        if token not in CLASSES.values(): return
        self.settings.setValue(f'view/{token}/kind',kind)
        self.settings.setValue(f'view/{token}/scene',scene)
        self.settings.sync()
    def _identity_summary(self):
        live='未知' if self.current_class is None else class_label(self.current_class)
        historical='无' if self.historical_class is None else class_label(self.historical_class)
        browsing=('自动跟随 '+live if self.browse=='自动' and self.current_class else
                  '显示历史职业 '+historical+'（实时身份未知）' if self.browse=='自动' and self.historical_class else
                  '自动（实时身份未知）' if self.browse=='自动' else class_label(self.browse))
        character='未提供'  # Format 10 当前不包含角色身份令牌。
        draft='未保存' if self.workspace.dirty else '已保存'
        return f' · 角色身份 {character} · 实时职业 {live} · 历史职业 {historical} · 浏览 {browsing} · 草稿 {draft}'
    def change_class(self): self.browse=self.class_box.currentData(); self.refresh_plans(preserve=False)
    def refresh_plans(self,preserve=True):
        token=(self.current_class or self.historical_class) if self.browse=='自动' else None if self.browse=='全部' else self.browse
        if token and not self.workspace.error: self.workspace.ensure_class(token)
        previous=tuple(self.selected[:3]) if preserve and self.selected else None
        scroll=self.plan_tree.verticalScrollBar().value(); selection=self.plan_tree.selectionModel(); blocked=selection.blockSignals(True)
        self.plans=class_plans(self.workspace.plans(),token) if (self.browse!='自动' or token) else []; self.selected=None; self.plan_model.clear(); self.row_model.removeRows(0,self.row_model.rowCount()); self.enable_editor(False)
        # 方案树展示顺序：APL 优先级推荐在最上、列表循环居中、增益与紧急在最下。
        # 只在展示层稳定排序，不改变数据层 collections() 的分组语义与导入导出顺序。
        plan_kind_order={'优先级推荐':0,'列表循环':1,'增益与紧急':2}
        self.plans=sorted(self.plans,key=lambda plan:plan_kind_order.get(plan[0],3))
        for i,(kind,cls,scene,rows) in enumerate(self.plans):
            name={'single':'方案一','multi':'方案二','third':'方案三'}.get(scene,scene)
            try:
                source='manual' if kind=='列表循环' else 'apl'
                if kind in ('列表循环','优先级推荐'): name=self.workspace.data['planNames'][cls.split(':')[0]][source].get(scene) or name
            except (KeyError,TypeError,AttributeError): pass
            short_kind={'优先级推荐':'APL','列表循环':'列表','增益与紧急':'增益'}.get(kind,kind)
            item=QStandardItem(f'{self._plan_mark(kind,cls,scene)}{short_kind} · {name} ({len(rows)})')
            support=''
            item.setToolTip(f'{kind} · {cls} · {scene} · 浏览方案；切换浏览不会启动输入'+support)
            item.setData(i,Qt.ItemDataRole.UserRole); self.plan_model.appendRow(item)
        self.plan_title.setText('请选择方案'); self.refresh_library(); self._sync_loop_mode()
        restored=None
        if previous:
            for i,plan in enumerate(self.plans):
                if tuple(plan[:3])==previous: restored=self.plan_model.index(i,0); break
        if not restored and not previous and token:
            remembered=self._remembered_plan(token)
            if remembered:
                for i,plan in enumerate(self.plans):
                    if tuple(plan[:3])==remembered: restored=self.plan_model.index(i,0); break
            if not restored:
                for i,plan in enumerate(self.plans):
                    if plan[0]=='优先级推荐' and plan[2]=='single': restored=self.plan_model.index(i,0); break
            if not restored and self.plans: restored=self.plan_model.index(0,0)
        if restored and restored.isValid(): selection.setCurrentIndex(restored,selection.SelectionFlag.ClearAndSelect|selection.SelectionFlag.Rows)
        else: selection.clearSelection(); selection.setCurrentIndex(self.plan_model.index(-1,0),selection.SelectionFlag.Clear)
        self.plan_tree.verticalScrollBar().setValue(scroll if preserve else 0); selection.blockSignals(blocked)
        if restored and restored.isValid(): self.select_plan(restored,self.plan_model.index(-1,0))
        else: self.refresh_rows(preserve=False)
        self.sync_dispatch_toggle()
    def select_plan(self,current,previous):
        i=current.data(Qt.ItemDataRole.UserRole) if current.isValid() else None
        self.selected=self.plans[i] if isinstance(i,int) and i<len(self.plans) else None
        self._remember_selected_view()
        self._sync_loop_mode()
        self.refresh_rows(preserve=False)
        self.sync_dispatch_toggle()
    def rename_plan(self):
        if not self.selected or self.selected[0] not in ('列表循环','优先级推荐'): return
        kind,cls,scene,_=self.selected; text,ok=QInputDialog.getText(self,'重命名方案','输入方案名称：')
        if not ok: return
        text=text.strip()
        if not text or len(text.encode('utf8'))>64 or any(ord(c)<32 or c=='|' for c in text): QMessageBox.warning(self,'名称无效','名称须为 1～64 字节，且不能包含控制字符或竖线。'); return
        try:
            db=copy.deepcopy(self.workspace.data); source='manual' if kind=='列表循环' else 'apl'
            names=db.setdefault('planNames',{}).setdefault(cls.split(':')[0],{}).setdefault(source,{})
            if not isinstance(names,dict): raise ValueError('名称配置格式未知')
            names[scene]=text; self.checkpoint(); self.workspace.data=db; self.refresh_plans()
        except (ValueError,TypeError,AttributeError) as e: QMessageBox.warning(self,'无法重命名',str(e))
    def toggle_plan(self):
        if not self.selected: return
        kind,cls,scene,_=self.selected
        try:
            db=copy.deepcopy(self.workspace.data)
            if kind=='增益与紧急':
                name=cls.split(':')[0]; group=db.setdefault('maintenance',{}).setdefault(name,{'enabled':False,'rows':{}})
                if not isinstance(group,dict) or type(group.get('enabled')) is not bool: raise ValueError('增益方案状态未知')
                group['enabled']=not group['enabled']
            else:
                source='manual' if kind=='列表循环' else 'apl'; group=db.setdefault('enabledPlans',{}).setdefault(source,{})
                if not isinstance(group,dict) or type(group.get(scene,scene=='single')) is not bool: raise ValueError('方案状态未知')
                group[scene]=not group.get(scene,scene=='single')
            self.checkpoint(); self.workspace.data=db; self.refresh_plans()
        except (ValueError,TypeError,AttributeError) as e: QMessageBox.warning(self,'无法切换方案',str(e))
    def select_active_plan(self):
        if not self.selected or self.selected[0] not in ('列表循环','优先级推荐'): return
        kind,_,scene,_=self.selected; source='manual' if kind=='列表循环' else 'apl'
        try:
            db=copy.deepcopy(self.workspace.data); enabled=(db.get('enabledPlans') or {}).get(source,{})
            if not isinstance(enabled,dict) or type(enabled.get(scene,scene=='single')) is not bool: raise ValueError('方案启用状态未知')
            selected=db.setdefault('selectedPlans',{})
            if not isinstance(selected,dict): raise ValueError('方案选择配置未知')
            # 选用即启用：设为选用方案时同步把该方案置为启用，避免"先启用再选用"两步操作。
            enabled[scene]=True; db.setdefault('enabledPlans',{})[source]=enabled
            selected[source]=scene; self.checkpoint(); self.workspace.data=db; self.refresh_plans()
        except (ValueError,TypeError,AttributeError) as e: QMessageBox.warning(self,'无法选择方案',str(e))
    def clear_plan(self):
        if not self.selected or self.selected[0] not in ('列表循环','优先级推荐'): return
        if QMessageBox.question(self,'清空方案','清空当前方案的全部技能条目？可在保存前撤销。',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes: return
        self.checkpoint(); self.selected[3].clear(); self.refresh_plans()
    def calibrate_plan_bar_ranks(self):
        """以技能名为锚点，把方案里旧等级ID替换为动作栏当前已学等级（对齐原版 RankAlignment）。"""
        if not self.selected or self.selected[0] not in ('列表循环','优先级推荐'):
            return
        fields=self.latest_fields
        actions=fields.get('动作目录') if isinstance(fields,dict) else None
        if not isinstance(actions,list) or not actions:
            QMessageBox.information(self,'按动作栏校准等级','未取得有效动作栏观察，请等待游戏帧稳定后重试。')
            return
        catalog=get_spell_name_catalog()
        try:
            changes=plan_bar_rank_preview(self.selected[3],actions,catalog)
        except (ValueError,TypeError,AttributeError) as e:
            QMessageBox.warning(self,'按动作栏校准等级','检测失败：'+str(e)); return
        summary='可替换 %d 项。'%len(changes)
        details=['第%s项：%s → %s（%s）'%('／'.join(map(str,item['path'])),item['old'],item['new'],item['name'])
                 for item in changes]
        if not changes:
            QMessageBox.information(self,'按动作栏校准等级',
                '未发现需要校准的条目。\n说明：仅当条目技能名唯一对应动作栏上另一个已学、主动、有绑定的技能时才替换；当前已精确匹配或无法可靠识别的条目保持原样。')
            return
        if QMessageBox.question(self,'按动作栏校准等级',
                summary+'仅改技能ID，策略与显式观察ID保留；可在保存前撤销。\n明细：\n'+'\n'.join(details[:12]),
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            return
        # 二次复核：帧身份与每一项的旧ID→新ID仍成立才写入，防止确认期间动作栏变化。
        latest=self.latest_fields
        current_actions=latest.get('动作目录') if isinstance(latest,dict) else None
        recheck=plan_bar_rank_preview(self.selected[3],current_actions,catalog)
        if {(i['path'],i['old'],i['new']) for i in recheck}!={(i['path'],i['old'],i['new']) for i in changes}:
            QMessageBox.information(self,'按动作栏校准等级','动作栏在确认期间已变化，请重新检测后再校准。')
            return
        self.checkpoint()
        for item in recheck:
            outer,inner=item['path']
            target=self.selected[3].get(outer) if isinstance(self.selected[3],dict) else None
            if not isinstance(target,dict): continue
            if inner is None:
                target['spellID']=item['new']
            else:
                group=target.get('group'); steps=group.get('steps') if isinstance(group,dict) else None
                if isinstance(steps,dict) and inner in steps and isinstance(steps[inner],dict):
                    steps[inner]['spellID']=item['new']
        if catalog.save(): self._spell_name_dirty=False
        self.statusBar().showMessage('草稿未保存：已按动作栏校准 %d 项技能等级。'%len(recheck),6000)
        self.refresh_rows()

    @staticmethod
    def _apply_bar_rank_changes(rows,changes):
        """按序号路径应用校准；路径来自 plan_bar_rank_preview 的 1 基遍历序号。"""
        if not isinstance(rows,dict) or not changes: return 0
        keys=list(rows.keys()); applied=0
        for item in changes:
            outer,inner=item.get('path',(None,None))
            if type(outer) is not int or not 1<=outer<=len(keys): continue
            row=rows.get(keys[outer-1])
            if not isinstance(row,dict): continue
            if inner is None:
                if row.get('spellID')==item.get('old'):
                    row['spellID']=item['new']; applied+=1
                continue
            group=row.get('group'); steps=group.get('steps') if isinstance(group,dict) else None
            if not isinstance(steps,dict) or type(inner) is not int or not 1<=inner<=len(steps): continue
            step=steps.get(list(steps.keys())[inner-1])
            if isinstance(step,dict) and step.get('spellID')==item.get('old'):
                step['spellID']=item['new']; applied+=1
        return applied

    def _startup_workspace_sync(self,fields):
        """启动后首次取得有效动作栏时，保守校准全部方案并保存一次。

        仅接受 plan_bar_rank_preview 的唯一、已学、主动且有绑定的同名技能候选；
        多义、未知或精确身份仍存在的条目保持原样。未取得动作栏前不写文件。
        """
        if self._startup_workspace_synced: return
        actions=fields.get('动作目录') if isinstance(fields,dict) else None
        if not isinstance(actions,list) or not actions: return
        self._startup_workspace_synced=True
        if self.workspace.error or self.priority_active or self.maintenance_active:
            self.statusBar().showMessage('启动工作区复核已跳过：工作区异常或已有派发运行。',6000)
            return
        try:
            catalog=get_spell_name_catalog(); data=self.workspace.data
            seen=set(); applied=0; plans=[]
            if isinstance(data,dict):
                groups=(data.get('classProfiles') or {},((data.get('apl') or {}).get('custom') or {}))
                for group in groups:
                    if not isinstance(group,dict): continue
                    # 两层结构：classProfiles[职业][场景] 与 apl.custom[职业][场景]。
                    for class_entry in group.values():
                        if not isinstance(class_entry,dict): continue
                        for rows in class_entry.values():
                            if not isinstance(rows,dict) or id(rows) in seen: continue
                            seen.add(id(rows)); plans.append(rows)
            for rows in plans:
                for change in plan_bar_rank_preview(rows,actions,catalog):
                    applied+=self._apply_bar_rank_changes(rows,(change,))
            if catalog.save(): self._spell_name_dirty=False
            self.refresh_plans(preserve=True)
            self.workspace.save()
            message=('启动工作区已自动校准 %d 项并保存。'%applied if applied else
                     '启动工作区已刷新并保存；没有需要校准的技能等级。')
            self.statusBar().showMessage(message,6000)
        except (ValueError,TypeError,OSError) as exc:
            self.statusBar().showMessage('启动工作区自动校准失败，未覆盖配置：'+str(exc),8000)

    def copy_plan(self):
        if not self.selected or self.selected[0] not in ('列表循环','优先级推荐'): return
        kind,cls,scene,rows=self.selected
        labels={'single':'方案一','multi':'方案二','third':'方案三'}
        choices=[(slot,labels[slot]) for slot in labels if slot!=scene]
        label,ok=QInputDialog.getItem(self,'复制方案','复制到：',[name for _,name in choices],0,False)
        if not ok: return
        destination=next(slot for slot,name in choices if name==label)
        if QMessageBox.question(self,'覆盖目标方案',f'将当前方案的技能列表复制到{label}？目标方案现有技能会被覆盖。',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes: return
        group=self.workspace.data['classProfiles'][cls] if kind=='列表循环' else self.workspace.data['apl']['custom'][cls[:-5]]
        self.checkpoint(); group[destination]=copy.deepcopy(rows); self.refresh_plans()
    def _row_index_for_path(self,path):
        if not path: return self.row_model.index(-1,0)
        def search(parent):
            for row in range(self.row_model.rowCount(parent)):
                index=self.row_model.index(row,0,parent)
                value=index.data(Qt.ItemDataRole.UserRole)
                if isinstance(value,(tuple,list)) and tuple(value)==tuple(path): return index
                found=search(index)
                if found.isValid(): return found
            return self.row_model.index(-1,0)
        return search(self.row_model.index(-1,0))
    def _condition_index_for_path(self,path):
        if not path: return self.strategy_model.index(-1,0)
        def search(parent):
            for row in range(self.strategy_model.rowCount(parent)):
                index=self.strategy_model.index(row,0,parent)
                value=index.data(Qt.ItemDataRole.UserRole)
                if isinstance(value,(tuple,list)) and tuple(value)==tuple(path): return index
                found=search(index)
                if found.isValid(): return found
            return self.strategy_model.index(-1,0)
        return search(self.strategy_model.index(-1,0))
    def _all_row_paths(self,parent=None):
        parent=parent if parent is not None else self.row_model.index(-1,0)
        paths=[]
        for row in range(self.row_model.rowCount(parent)):
            index=self.row_model.index(row,0,parent)
            value=index.data(Qt.ItemDataRole.UserRole)
            if isinstance(value,(tuple,list)):
                paths.append((tuple(value),index))
            paths.extend(self._all_row_paths(index))
        return paths
    def _plan_mark(self,kind,cls,scene):
        """仅用于方案树显示的使用中/启用标记；只读配置，不改变选中与派发语义。"""
        try:
            data=self.workspace.data
            if kind=='增益与紧急':
                group=(data.get('maintenance') or {}).get(cls.split(':')[0])
                return '● ' if isinstance(group,dict) and group.get('enabled') is True else '× '
            source='manual' if kind=='列表循环' else 'apl'
            enabled=(data.get('enabledPlans') or {}).get(source) or {}
            on=enabled.get(scene,scene=='single') is True
            selected=(data.get('selectedPlans') or {}).get(source)
            return '● ' if on and selected==scene else ('○ ' if on else '× ')
        except (AttributeError,TypeError,KeyError):
            return ''
    def refresh_rows(self,preserve=True,select_path=None,restore_condition=None):
        current=self.rows.currentIndex()
        old_path=current.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole) if current.isValid() else None
        if not isinstance(old_path,(tuple,list)): old_path=None
        scroll=self.rows.verticalScrollBar().value()
        expanded={tuple(path) for path,index in self._all_row_paths() if self.rows.isExpanded(index)} if preserve else set()
        selection=self.rows.selectionModel(); blocked=selection.blockSignals(True)
        self.row_model.removeRows(0,self.row_model.rowCount()); self.enable_editor(False)
        if not self.selected:
            selection.clearSelection(); selection.setCurrentIndex(self.row_model.index(-1,0),selection.SelectionFlag.Clear)
            selection.blockSignals(blocked); self.select_row(self.row_model.index(-1,0),self.row_model.index(-1,0)); return
        kind,cls,scene,rows=self.selected
        try:
            if kind=='增益与紧急':
                config=(self.workspace.data.get('maintenance') or {}).get(cls.split(':')[0],{}); enabled=config.get('enabled',False)
                state='启用' if enabled is True else '停用' if enabled is False else '未知'
            else:
                source='manual' if kind=='列表循环' else 'apl'; enabled=(self.workspace.data.get('enabledPlans') or {}).get(source,{})
                selected=(self.workspace.data.get('selectedPlans') or {}).get(source,'single')
                active=enabled.get(scene,scene=='single')
                state='启用' if active is True else '停用' if active is False else '未知'
                if selected==scene: state+=' · 草稿选用'
                saved_selected=(self.workspace.saved or {}).get('selectedPlans',{}) if isinstance(self.workspace.saved,dict) else {}
                if isinstance(saved_selected,dict) and saved_selected.get(source)==scene: state+=' · 已保存选用'
        except (AttributeError,TypeError): state='未知'
        names={'single':'方案一','multi':'方案二','third':'方案三'}
        name=names.get(scene,scene)
        if kind in ('优先级推荐','列表循环'):
            source='manual' if kind=='列表循环' else 'apl'
            name=(((self.workspace.data.get('planNames') or {}).get(cls.split(':')[0]) or {}).get(source) or {}).get(scene) or name
        self.plan_title.setText(f'{kind} · {name} · {state} · '+('草稿未保存' if self.workspace.dirty else '已保存'))
        plan_item=self.plan_model.itemFromIndex(self.plan_tree.currentIndex())
        if plan_item:
            short_kind={'优先级推荐':'APL','列表循环':'列表','增益与紧急':'增益'}.get(kind,kind)
            plan_item.setText(f'{self._plan_mark(kind,cls,scene)}{short_kind} · {name} ({len(rows)})')
        for k,row in sorted(rows.items(),key=lambda x:str(x[0]).zfill(8)):
            if not isinstance(row,dict): continue
            self.append_row(None,(k,),row)
            group=row.get('group')
            if isinstance(group,dict) and isinstance(group.get('steps'),dict):
                parent=self.row_model.item(self.row_model.rowCount()-1,0)
                for step,child in group['steps'].items():
                    if isinstance(child,dict): self.append_row(parent,(k,step),child)
        if preserve:
            for path,index in self._all_row_paths(): self.rows.setExpanded(index,path in expanded)
        else: self.rows.expandAll()
        self.rows.resizeColumnToContents(0)
        wanted=select_path if select_path is not None else old_path if preserve else None
        index=self._row_index_for_path(wanted) if wanted else self.row_model.index(-1,0)
        if index.isValid(): selection.setCurrentIndex(index,selection.SelectionFlag.ClearAndSelect|selection.SelectionFlag.Rows)
        else: selection.clearSelection(); selection.setCurrentIndex(self.row_model.index(-1,0),selection.SelectionFlag.Clear)
        self.rows.verticalScrollBar().setValue(scroll if preserve else 0)
        selection.blockSignals(blocked)
        self.select_row(self.rows.currentIndex(),self.row_model.index(-1,0),auto_first=False)
        if restore_condition:
            condition_index=self._condition_index_for_path(restore_condition)
            if condition_index.isValid(): self.strategy_tree.setCurrentIndex(condition_index)
    def _display_skill_name(self,row):
        sid=row.get('spellID'); explicit=row.get('name'); is_item=row.get('kind')=='item'
        if explicit and explicit!='名称未知': return explicit
        for action in self.actions:
            if (isinstance(action,dict) and action.get('id')==sid
                    and (action.get('kind')=='item' if is_item else action.get('kind') in ('spell','macro'))
                    and action.get('name') and action.get('name')!='名称未知'):
                return action['name']
        for index in range(self.library_model.rowCount()):
            action=self.library_model.item(index).data(Qt.ItemDataRole.UserRole)
            if (isinstance(action,dict)
                    and (action.get('kind')=='item' if is_item else action.get('kind')=='spell')
                    and action.get('source') in (('item',) if is_item else ('actionbar_spell','macro','spellbook','plan'))
                    and action.get('id')==sid and action.get('name')
                    and action.get('name')!='名称未知'):
                return action['name']
        if is_item: return '物品 '+str(sid)
        # 固化目录兜底：行内无 name、当前帧与库都取不到时，反查历史观察目录。
        catalog_name=get_spell_name_catalog().name_of(sid)
        if catalog_name: return catalog_name
        return '名称未知'
    def append_row(self,parent,path,row):
        sid=row.get('spellID'); group=row.get('group'); group_name=group.get('name') if isinstance(group,dict) else None
        is_group=isinstance(group,dict)
        is_step=bool(parent) and len(path)==2
        is_item=row.get('kind')=='item'
        binding=next((key_label(x.get('key')) for x in self.actions
                      if x.get('id')==sid and (x.get('kind')=='item' if is_item else x.get('kind') in ('spell','macro'))
                      and key_label(x.get('key'))),None)
        # 技能表保持首列顶格（图标贴左），因此不能靠缩进表达层级。改用文本标识 + 字重 + 颜色
        # 三通道区分：父行显示组名/步骤数/轮数并加粗主色，子步骤用序号与缩进符号并着次要色；
        # 普通技能行维持『名称 / ID』原格式不变。这样既满足顶格，又能一眼看出技能组层级。
        if is_group:
            steps=group.get('steps') if isinstance(group.get('steps'),dict) else {}
            rounds=group.get('rounds',1) if type(group.get('rounds',1)) is int else 1
            name='▣ ' + str(group_name or '未命名技能组') + f' · {len(steps)}步 × {rounds}轮'
        elif is_step:
            name='└ ' + str(path[1]) + '. ' + str(self._display_skill_name(row))
        else:
            name=str(self._display_skill_name(row))
        label=str(name)+' / '+str(sid or '—')
        enabled=bool(row.get('enabled',True))
        items=[QStandardItem(label),QStandardItem(binding or '—'),QStandardItem('启用' if enabled else '停用'),QStandardItem(str(len(row.get('strategies') or {}))+' 组')]
        if not enabled:
            # 停用条目在状态列用主危险色加粗 + 浅红底显著标记，避免与启用项混淆。
            items[2].setForeground(QColor(DANGER))
            items[2].setBackground(QBrush(QColor(DANGER_LIGHT)))
            state_font=items[2].font(); state_font.setBold(True); items[2].setFont(state_font)
        if is_group or is_step:
            font=items[0].font(); font.setBold(is_group); items[0].setFont(font)
            items[0].setForeground(QColor(PRIMARY_DARK if is_group else TEXT_SUB))
        identity=('item' if is_item else 'spell',sid)
        items[0].setData(path,Qt.ItemDataRole.UserRole); items[0].setData(identity,Qt.ItemDataRole.UserRole+1); items[0].setIcon(self.assets.icon(identity[0],sid))
        (parent.appendRow(items) if parent else self.row_model.appendRow(items))
    def selected_priority_usage(self):
        expected=self.priority_config; current=self.selected
        if (expected and current and current[0]=='优先级推荐'
                and current[1].split(':')[0]==expected[0] and current[2]==expected[1]
                and current[3]==expected[2]):
            return dict(self.priority_usage_counts)
        return {}
    def selected_row(self):
        index=self.rows.currentIndex(); path=index.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole) if index.isValid() else None
        if not self.selected or not isinstance(path,(tuple,list)) or not path: return None,None
        row=self.selected[3].get(path[0]); row=((row.get('group') or {}).get('steps') or {}).get(path[1]) if len(path)==2 and isinstance(row,dict) else row
        return path,row if isinstance(row,dict) else None
    def enable_editor(self,enabled):
        for w in (self.enabled,self.repeat,self.repeat_label,self.skip,self.target,self.trigger,self.cd,self.scope,self.preempt,self.preempt_channel,self.emergency,self.after,self.group_exit,self.group_maintain,self.adopt_cast): w.setEnabled(enabled)
        self.group_name.setEnabled(False); self.group_rounds.setEnabled(False)
    @staticmethod
    def _set_mode_options(combo,field,mode):
        model=combo.model()
        for index in range(combo.count()):
            value=combo.itemData(index)
            if value is None: continue
            item=model.item(index) if hasattr(model,'item') else None
            if item is not None: item.setEnabled(is_mode_value_supported(field,value,mode))
    def _flush_current_editor(self):
        """切换技能前把当前条件编辑器里尚未落地的编辑同步写回（静默，不改选中/不重建）。

        InlineCondition 的 editingFinished 走 QTimer 延迟提交；若此时切换技能，
        clear_inline 会销毁编辑器，延迟提交被 isValid 守卫丢弃，编辑就丢了。
        这里在编辑器仍存活、仍关联旧技能时同步 apply 一次，走捕获 path 静默写回。
        """
        editor=self.inline_area.widget()
        if editor is None or not hasattr(editor,'apply'): return
        # 只读的旧版／未知条件编辑器没有 current_kind，apply 会崩溃；跳过。
        if not getattr(editor,'current_kind',None): return
        self._flushing_inline=True
        try:
            editor.apply()
        finally:
            self._flushing_inline=False
    def _first_condition_index(self):
        """策略树中第一个条件节点（第一个策略的第一个条件）；无则返回无效索引。"""
        for r in range(self.strategy_model.rowCount()):
            mode=self.strategy_model.index(r,0)
            for g in range(self.strategy_model.rowCount(mode)):
                group=self.strategy_model.index(g,0,mode)
                for c in range(self.strategy_model.rowCount(group)):
                    cond=self.strategy_model.index(c,0,group)
                    if isinstance(cond.data(Qt.ItemDataRole.UserRole),(tuple,list)): return cond
        return self.strategy_model.index(-1,0)
    def select_row(self,current,previous,auto_first=True):
        self._flush_current_editor()
        path,row=self.selected_row(); self.enable_editor(row is not None)
        if row is None: self.row_title.setText('未选中技能'); self.strategy_model.clear(); self.clear_inline(); self._resize_strategy_tree(); return
        self.row_title.setText(str(self._display_skill_name(row))+' · '+str(row.get('spellID','—')))
        controls=(self.enabled,self.repeat,self.skip,self.target,self.trigger,self.cd,self.group_name,self.group_rounds,self.scope,self.preempt,self.preempt_channel,self.emergency,self.after,self.group_exit,self.group_maintain,self.adopt_cast)
        for w in controls: w.blockSignals(True)
        self.enabled.setChecked(row.get('enabled',True) is not False); self.repeat.setValue(row.get('repeatCount',1) if type(row.get('repeatCount',1)) is int else 1); self.skip.setChecked(row.get('skipUnavailable') is True)
        target=row.get('targetMode','auto'); behavior=row.get('behavior') if isinstance(row.get('behavior'),dict) else {}; trigger=behavior.get('trigger','continuous')
        self.target.setCurrentIndex(('auto','self','friendly','enemy','ground').index(target) if target in ('auto','self','friendly','enemy','ground') else -1)
        self.trigger.setCurrentIndex(('continuous','edge','target','combat').index(trigger) if trigger in ('continuous','edge','target','combat') else -1)
        self.scope.setCurrentIndex(self.scope.findData(behavior.get('scope','entry'))); self.preempt.setChecked(behavior.get('preempt') is True); self.preempt_channel.setChecked(behavior.get('preemptChannel') is True)
        self.emergency.setChecked(behavior.get('emergency') is True); self.after.setCurrentIndex(self.after.findData(behavior.get('after','resume')))
        seconds=0
        for strategy in (row.get('strategies') or {}).values() if isinstance(row.get('strategies') or {},dict) else ():
            if isinstance(strategy,dict):
                for condition in (strategy.get('conditions') or {}).values() if isinstance(strategy.get('conditions') or {},dict) else ():
                    if isinstance(condition,dict) and condition.get('kind')=='internalCooldown' and type(condition.get('threshold')) in (int,float): seconds=condition['threshold']
        self.cd.setValue(seconds); self.show_strategies(row)
        # 切换技能（用户点击技能行）时，策略列表默认选中该技能第一个策略的
        # 第一个条件，编辑区随之展示它；没有策略则策略树为空、编辑区不展示。
        # 刷新（save_strategies 后）走 auto_first=False，保留 restore_condition 指定项。
        if auto_first:
            first=self._first_condition_index()
            if first.isValid(): self.strategy_tree.setCurrentIndex(first)
            else: self.strategy_tree.clearSelection(); self.clear_inline()
        self.update_strategy_preview(row)
        group=row.get('group') if isinstance(row.get('group'),dict) else None
        is_priority_parent=self.selected and self.selected[0]=='优先级推荐' and len(path)==1
        self.skip.setEnabled(not is_priority_parent)
        repeat_is_sequence_step=(self.selected and self.selected[0]=='列表循环') or (self.selected and self.selected[0]=='优先级推荐' and len(path)==2)
        self.skip.setEnabled(bool(repeat_is_sequence_step))
        self.skill_form.setRowVisible(self.skip,bool(repeat_is_sequence_step))
        self.repeat.setEnabled(bool(repeat_is_sequence_step))
        self.repeat_label.setEnabled(bool(repeat_is_sequence_step))
        self.skill_form.setRowVisible(self.repeat,bool(repeat_is_sequence_step))
        self.group_name.setEnabled(group is not None); self.group_rounds.setEnabled(group is not None)
        self.group_name.setText(str(group.get('name','')) if group else ''); self.group_rounds.setValue(group.get('rounds',1) if group and type(group.get('rounds',1)) is int else 1)
        self.group_exit.setCurrentIndex(self.group_exit.findData(group.get('exit','next') if group else 'next'))
        self.group_maintain.setChecked(group.get('maintain') is True if group else False); self.adopt_cast.setChecked(group.get('adoptCurrentCast') is True if group else False)
        group_enabled=group is not None and len(path)==1
        for w in (self.group_exit,self.group_maintain,self.adopt_cast): w.setEnabled(group_enabled)
        is_apl=self.selected and self.selected[0]=='优先级推荐' and group is None
        is_list=self.selected and self.selected[0]=='列表循环' and group is None
        is_maintenance=self.selected and self.selected[0]=='增益与紧急'
        mode='priority' if is_apl else 'list' if is_list or (self.selected and self.selected[0]=='列表循环') else 'maintenance' if is_maintenance else 'public'
        self._set_mode_options(self.target,'targetMode',mode)
        self._set_mode_options(self.trigger,'trigger',mode)
        self._set_mode_options(self.scope,'scope',mode)
        self._set_mode_options(self.after,'after',mode)
        self.scope.setEnabled(bool(is_apl or is_list))
        # 这些高级开关在能力表中所有模式都只登记了 false。按 AGENTS.md：
        # 未实现旧值仍显示且可改回已实现值；已是唯一允许值时禁用交互，避免
        # 勾选未接入值后被 update_field 回滚的误导。未来放开 true 会自动恢复。
        def enabled_by_capability(checkbox,field):
            choices=[value for value in (True,False) if is_mode_value_supported(field,value,mode)]
            if len(choices)==1:
                checkbox.setEnabled(checkbox.isChecked()!=choices[0])
            else:
                checkbox.setEnabled(True)
        enabled_by_capability(self.preempt,'preempt')
        enabled_by_capability(self.preempt_channel,'preemptChannel')
        enabled_by_capability(self.emergency,'emergency')
        if self.preempt_channel.isEnabled() and not self.preempt.isChecked():
            self.preempt_channel.setEnabled(False)
        self.after.setEnabled(bool(is_apl or is_list or is_maintenance))
        unsupported=[]
        if not is_mode_value_supported('targetMode',target,mode): unsupported.append('指定目标方式：'+str(target))
        behavior_values=(('trigger','触发方式',trigger),('scope','使用额度范围',behavior.get('scope','entry')),
                         ('preempt','抢占当前施法',behavior.get('preempt',False)),
                         ('preemptChannel','抢占引导',behavior.get('preemptChannel',False)),
                         ('emergency','紧急规则',behavior.get('emergency',False)),
                         ('after','紧急后操作',behavior.get('after','resume')))
        behavior_labels={'continuous':'持续','edge':'条件重触发','target':'每目标','combat':'每战斗',
                         'entry':'本条目额度','spell':'按技能共享额度','resume':'继续技能组','exit':'退出技能组'}
        for field,label,value in behavior_values:
            if not is_mode_value_supported(field,value,mode):
                shown=behavior_labels.get(value,'开启' if value is True else '关闭' if value is False else str(value))
                unsupported.append(label+'：'+shown)
        if is_maintenance and (self.selected[1].split(':')[0] not in MAINTENANCE_SUPPORTED_CLASSES):
            unsupported.append('增益维护方案职业未知')
        self.advanced_notice.setText(('当前配置包含未接入属性：'+ '、'.join(unsupported)+'。旧值已保留；该配置不能据此形成有效运行候选。'
                                      if unsupported else
                                      '能力提示：APL／列表支持自动目标及持续、条件重触发、每目标选择周期、每战斗触发；每目标周期只按公开选择代次记录，不推断目标实体 GUID。增益维护对全部职业开放自动／自身目标和持续触发，支持法术、宏与物品条目，脱战也可补增益／使用物品。抢占、紧急规则及退出后操作已按原版语义接入，需公开停止宏绑定与精确读条身份方可生效。'))
        for w in controls: w.blockSignals(False)
    def update_field(self,key,value,path=None):
        if path is None:
            path,row=self.selected_row()
        else:
            path=tuple(path); row=self.selected[3].get(path[0]) if self.selected else None
            if len(path)==2 and isinstance(row,dict):
                row=((row.get('group') or {}).get('steps') or {}).get(path[1])
            row=row if isinstance(row,dict) else None
        if not row: return
        # value=None 作为“切换当前布尔值”的哨兵，供双击状态列使用。
        if key=='enabled' and value is None: value=row.get('enabled',True) is False
        if key in ('targetMode','trigger','scope','preempt','preemptChannel','emergency','after'):
            mode,_class_token=self._condition_context()
            if not is_mode_value_supported(key,value,mode):
                self.statusBar().showMessage('该高级属性当前未接入运行入口；原配置保留，不能新增此值。',7000)
                self.refresh_rows(select_path=tuple(path))
                return
        if key not in ('trigger','internalCooldown') and row.get(key)==value: return
        try:
            updated=set_behavior(row,{key:value}) if key in ('trigger','scope','emergency','after','preempt','preemptChannel') else set_internal_cd(row,value) if key=='internalCooldown' else set_fields(row,{key:value})
            if updated==row: return
            if len(path)>1:
                parent=self.selected[3][path[0]]; steps=copy.deepcopy(parent['group']['steps']); steps[path[1]]=updated
                updated=replace_group(parent,{},steps)
            self.checkpoint(); self.selected[3][path[0]]=updated
            self.statusBar().showMessage('草稿未保存',5000); self.refresh_rows(select_path=tuple(path))
        except ValueError as e: QMessageBox.warning(self,'设置无效',str(e))
    def toggle_row_enabled(self,index):
        """双击技能表任意行切换该条目的启用/停用；只改草稿，不动运行与门禁。"""
        if not index.isValid() or not self.selected: return
        path=index.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
        if not isinstance(path,(tuple,list)) or not path: return
        self.update_field('enabled',None,tuple(path))
    def commit_cd(self):
        # 箭头步进会改变 QDoubleSpinBox.value()，但不一定将 lineEdit 标记为已修改。
        # 先解释尚未提交的文本，再无条件同步当前数值；相同值由 update_field 去重。
        self.cd.interpretText()
        self.update_field('internalCooldown',self.cd.value())
        self.cd.lineEdit().setModified(False)
    def update_group(self,key,value):
        path,row=self.selected_row()
        if not row or len(path)!=1 or not isinstance(row.get('group'),dict) or key not in ('name','rounds','exit','maintain','adoptCurrentCast') or row['group'].get(key)==value: return
        try:
            updated=replace_group(row,{key:value},row['group'].get('steps'))
            self.checkpoint(); self.selected[3][path[0]]=updated; self.refresh_rows(select_path=tuple(path))
        except (ValueError,TypeError,KeyError) as e: QMessageBox.warning(self,'技能组设置无效',str(e))
    def _resize_strategy_tree(self):
        """策略条件列表按可见行数展开高度；空列表改为轻量占位，不留大片空白卡片。"""
        def count(parent=None):
            parent=parent if parent is not None else self.strategy_model.index(-1,0)
            total=0
            for row in range(self.strategy_model.rowCount(parent)):
                index=self.strategy_model.index(row,0,parent)
                total+=1
                if self.strategy_tree.isExpanded(index): total+=count(index)
            return total
        rows=count(); has_rows=rows>0
        # 空态：隐藏树与规则说明，只留一行占位；有内容时反过来。
        self.strategy_tree.setVisible(has_rows)
        self.strategy_hint.setVisible(has_rows)
        self.strategy_empty.setVisible(not has_rows)
        if not has_rows:
            self.structure_card.setFixedHeight(self.strategy_empty.sizeHint().height()+36)
            return
        self.structure_card.setMaximumHeight(16777215)
        line=self.strategy_tree.sizeHintForRow(0)
        if line<=0: line=22
        self.strategy_tree.setFixedHeight(min(max(rows*line+8,28),1200))
    def _resize_inline_area(self):
        """编辑条件按内容自然高度展开；无选中条件时收起卡片不留空白。"""
        widget=self.inline_area.widget()
        if widget is None:
            self.inline_area.setFixedHeight(0)
            # 空态只保留标题，避免整张卡片空占空间。
            self.edit_card.setFixedHeight(34)
            return
        self.edit_card.setMaximumHeight(16777215)
        self.inline_area.setFixedHeight(min(max(widget.sizeHint().height()+8,40),1200))
    def show_strategies(self,row):
        self.strategy_model.clear(); self._resize_strategy_tree(); strategies=row.get('strategies') or {}
        if not isinstance(strategies,dict): self.strategy_model.appendRow(QStandardItem('策略结构未知，已保留')); self._resize_strategy_tree(); return
        roots={}
        for si,group in strategies.items():
            if not isinstance(group,dict): self.strategy_model.appendRow(QStandardItem('未知策略，已保留')); continue
            mode=group.get('mode')
            if mode not in roots:
                title='使用策略（任一组满足即可）' if mode=='use' else '跳过策略（任一组满足即跳过）' if mode=='skip' else '未知策略'
                roots[mode]=QStandardItem(title); self.strategy_model.appendRow(roots[mode])
            parent=QStandardItem('规则 '+str(si)+' · 本组条件全部满足'); parent.setData((si,),Qt.ItemDataRole.UserRole); roots[mode].appendRow(parent)
            for ci,c in (group.get('conditions') or {}).items() if isinstance(group.get('conditions') or {},dict) else ():
                title=KINDS.get(c.get('kind'),str(c.get('kind','未知'))) if isinstance(c,dict) else '未知条件'
                details=[]
                if isinstance(c,dict):
                    if c.get('kind') in ('enemies','nearbyEnemies','comboPoints','arcaneBlastStacks','distance'):
                        low=c.get('min'); high=c.get('max'); details.append(str(low) if low is not None else '不限')
                        details.append('至 '+(str(high) if high is not None else '不限'))
                        if c.get('radius') is not None: details.append(str(c['radius'])+' 码内')
                    elif c.get('kind')=='targetType': details.append(str(c.get('target','未知')))
                    elif c.get('kind')=='targetClassification':
                        details.append(dict(CONDITION_CAPABILITIES['targetClassification']['values']).get(c.get('classification'),'未知'))
                    elif c.get('kind')=='targetCreatureType':
                        details.append(dict(CONDITION_CAPABILITIES['targetCreatureType']['values']).get(c.get('creatureType'),'未知'))
                    elif c.get('kind')=='targetIsPlayer':
                        details.append('玩家' if c.get('value') is True else 'NPC' if c.get('value') is False else '未知')
                    elif c.get('kind')=='targetDead':
                        details.append('已死亡' if c.get('value') is True else '存活' if c.get('value') is False else '未知')
                    else:
                        state=c.get('value')
                        if type(state) is bool: details.append('存在' if state else '不存在')
                        if c.get('control'): details.append(str(c['control']))
                    if c.get('kind') in ('cdmBuff','cdmCooldown'):
                        if c.get('cdmSpellID') is not None:
                            category={0:'核心冷却',1:'功能冷却',2:'增益图标',3:'增益条'}.get(c.get('cdmCategory'))
                            details.append('CDM SpellID %s' % c.get('cdmSpellID'))
                            if category: details.append(category)
                        elif c.get('cooldownID') is not None:
                            details.append('旧式 CDM 身份')
                        elif c.get('spellID') is not None:
                            details.append('旧式 CDM SpellID %s' % c.get('spellID'))
                    elif c.get('kind')=='auraPresence' and c.get('spellID') is not None:
                        details.append('光环 SpellID %s' % c.get('spellID'))
                    elif c.get('spellID') is not None: details.append('ID '+str(c['spellID']))
                child=QStandardItem(title+(' · '+' · '.join(details) if details else '')); child.setData((si,ci),Qt.ItemDataRole.UserRole); parent.appendRow(child)
        self.strategy_tree.expandAll(); self._resize_strategy_tree()
    def update_qualification_diagnostic(self,row):
        from strategy_preview import action_public_state, item_public_state, public_state
        from condition_capabilities import legacy_qualification_notes
        from skill_eligibility import unit_range_eligibility
        if not isinstance(row,dict):
            self.qualification_diagnostic.setText('默认技能资格：请选择技能'); return
        fields=self.latest_fields
        # 同一帧只构造一次完整公开状态，避免重复遍历动作目录与 CDM 分页。
        now=time.monotonic()
        state=public_state(fields,now,mode='priority',
                           arcane_stack_window=getattr(self,'arcane_stack_window',None)) if isinstance(fields,dict) else None
        if row.get('kind')=='item':
            sid=row.get('spellID'); actions=fields.get('动作目录') if isinstance(fields,dict) else None
            info=item_public_state(actions,sid)
            def item_status(key,yes,no):
                value=info.get(key)
                return yes if value is True else no if value is False else 'UNKNOWN'
            text=('默认物品资格（只读；不代表已经允许输入）\n'+'；'.join([
                '物品：'+str(self._display_skill_name(row)),
                '冷却：'+item_status('cooldown_active','冷却中','就绪'),
                '可用性：'+item_status('usable','可用','不可用'),
                '资源：'+item_status('power_ok','足够','不足'),
                '单位范围原始状态：'+item_status('in_range','范围内','超出范围'),
                '逐动作失控资格：'+item_status('loss_control_clear','无限制','受限')])+
                '\n物品没有已学／被动属性；可用／资源／范围／失控／冷却 UNKNOWN 按现有约束不否决（仅明确冷却中阻断）。')
            notes=legacy_qualification_notes(row)
            self.qualification_diagnostic.setText(text+('\n旧策略检查：'+'；'.join(notes) if notes else ''))
            return
        if state is None:
            text='默认技能资格：观察未知或过期，不能作为有效资格。'
        else:
            sid=row.get('spellID'); metadata=fields.get('技能属性目录',{})
            values=action_public_state(fields.get('动作目录'),metadata)
            def status(key,yes,no):
                value=values.get(key,{}).get(sid)
                return yes if value is True else no if value is False else 'UNKNOWN'
            raw=values.get('in_range',{}).get(sid)
            range_state=unit_range_eligibility(raw,metadata.get(sid) if isinstance(metadata,dict) else None,sid,
                target_mode=row.get('targetMode','auto'),target_relation=(state or {}).get('target_type'))
            text='默认技能资格（只读；不代表已经允许输入）\n'+'；'.join([
                '已学：'+status('learned','已学习','未学习'),
                '被动属性：'+status('passive','被动','主动'),
                '冷却：'+status('cooldown_active','冷却中','就绪'),
                '可用性：'+status('usable','可用','不可用'),
                '资源：'+status('power_ok','足够','不足'),
                '单位范围适用性：'+str(range_state)+'（原始 '+str(raw)+'）',
                '逐技能失控资格：'+status('loss_control_clear','无限制','受限')])
            text+='\n可用／资源／范围／逐技能失控／冷却 UNKNOWN 按现有约束不否决（仅明确冷却中阻断）；已学未知不能确认为合格；被动属性 UNKNOWN 不单独否决，也不代表已确认主动。'
        from spellbook_attributes import skill_attribute_status,STATUS_NAMES
        report=(fields or {}).get('法术书属性诊断',getattr(self,'skill_attribute_diagnostics',{}))
        code=skill_attribute_status(report,row.get('spellID'))
        text+='\n法术书属性：'+STATUS_NAMES.get(code,code)+'（'+code+'）；'+str(report.get('reason','尚未加载诊断'))
        if code in ('BUILD_MISMATCH','PRODUCT_MISMATCH'):
            text+='；本地 '+str(report.get('expected'))+'，已存目录 '+str(report.get('available',[]))
        notes=legacy_qualification_notes(row)
        self.qualification_diagnostic.setText(text+('\n旧策略检查：'+'；'.join(notes) if notes else ''))

    def update_strategy_preview(self,row=None):
        if row is None: _,row=self.selected_row()
        self.update_qualification_diagnostic(row)
        if self.selected and self.selected[0]=='优先级推荐':
            class_token=self.selected[1].split(':')[0] if isinstance(self.selected[1],str) else None
            scene=self.selected[2] if isinstance(self.selected[2],str) else None
            now=time.monotonic(); runtime=self.cast_history.state_for_rows(self.selected[3],now,class_token)
            runtime['priority_usage_counts']=self.selected_priority_usage()
            active_apl=(self.dispatch_kind=='priority'
                and isinstance(self.priority_config,tuple) and len(self.priority_config)>=3
                and self.priority_config[0]==class_token and self.priority_config[1]==scene
                and self.priority_config[2]==self.selected[3]
                and (self.priority_active or self.priority_paused_config==(class_token,scene,self.selected[3])))
            if active_apl:
                runtime['group_consumed']=self.priority_group_consumed
                if self.priority_group_run is not None and type(self.priority_group_index) is int:
                    runtime['priority_group_run']=self.priority_group_run
                    runtime['priority_group_index']=self.priority_group_index
            runtime['arcane_stack_window']=self.arcane_stack_window
            # 与 HUD/正式派发共用真值门槛：只读预览面板在 2 层/抑制态下
            # 也应显示排除奥冲后的候选，避免面板与 HUD/实发分叉。
            runtime['arcane_gate_truth']=True
            report=preview_priority(self.selected[3],self.latest_fields,now,runtime_state=runtime,
                                    trigger_policy=self.priority_trigger_policy,
                                    trigger_namespace=(class_token,scene,'apl') if class_token and scene else None)
            candidate=report.get('candidate')
            if candidate:
                title='当前候选：第 %s 项 · ID %s · %s' % (candidate['index'],candidate['spellID'],candidate['binding'])
            else: title='当前候选：'+report.get('status','UNKNOWN')
            lines=['优先级只读预览：'+title,report.get('reason','原因未知')]
            for item in report.get('rows',[])[:8]:
                lines.append('%s · ID %s · %s · %s' % (
                    item.get('index','?'),item.get('spellID','?'),item.get('result'),
                    item.get('reason','原因未知')))
            lines.append('有效的 CDM／光环 NATIVE_VISUAL 按能力表参与 APL 求值，来源和质量保持原样。')
            lines.append('预览不代表目标选择、输入门禁已放行或已经派发。')
            self.strategy_preview.setText('\n'.join(lines)); return
        if not isinstance(row,dict):
            self.strategy_preview.setText('策略条件预览：请选择条目'); return
        mode,class_token=self._condition_context()
        now=time.monotonic(); runtime=self.cast_history.state_for_rows({1:row},now,class_token)
        result,reason=preview_row(row,self.latest_fields,now,mode=mode,
            runtime_state=runtime)
        label='满足' if result is True else '不满足' if result is False else '未知'
        source_note=('已验证的 NATIVE_VISUAL 可参与此模式求值；来源不会改标为 PUBLIC。'
                     if mode in ('priority','list') else '当前模式不消费 NATIVE_VISUAL。')
        self.strategy_preview.setText('策略条件预览：'+label+' · '+reason+
            '（'+source_note+'不代表技能可用、输入门禁已放行或已派发）')
    def _condition_context(self):
        if not self.selected: return 'public',None
        kind,class_ref=self.selected[0],self.selected[1]
        token=class_ref.split(':')[0] if isinstance(class_ref,str) else None
        return {'优先级推荐':'priority','列表循环':'list','增益与紧急':'maintenance'}.get(kind,'public'),token
    def select_condition(self,current,previous):
        chosen=current.data(Qt.ItemDataRole.UserRole) if current.isValid() else None
        path,row=self.selected_row()
        if not row or not isinstance(chosen,(tuple,list)) or len(chosen)!=2:
            self.clear_inline(); return
        try: condition=row['strategies'][chosen[0]]['conditions'][chosen[1]]
        except (KeyError,TypeError): self.clear_inline(); return
        identity=tuple(chosen); selected=tuple(path)
        state={'old':copy.deepcopy(condition)}
        def commit(value):
            # 按编辑器创建时捕获的 path 写回，不再依赖 self.selected_row()：
            # 切换技能时失焦触发的延迟提交必须写回原技能，而不是被
            # "当前条目已变化"校验拒绝后丢弃。state 记录最近一次提交值，
            # 供同一编辑器连续编辑时的旧值校验使用。
            self._write_condition(selected,identity,state['old'],value,refresh=not getattr(self,'_flushing_inline',False))
            state['old']=copy.deepcopy(value)
        mode,class_token=self._condition_context()
        # 先摘下旧编辑器并延迟删除，避免 setWidget 同步销毁旧控件树时，
        # 若其输入框仍在处理 focusOutEvent 而触发 0xc0000005。
        self.clear_inline()
        self.inline_area.setWidget(InlineCondition(condition,commit,self.inline_area,
            cdm_entries=self.cdm_condition_entries(),mode=mode,class_token=class_token,parent_spell_id=row.get('spellID')))
        self._resize_inline_area()
    def clear_inline(self):
        old=self.inline_area.takeWidget()
        if old: old.deleteLater()
        self.inline_area.setFixedHeight(0)
        if hasattr(self,'edit_card'): self.edit_card.setFixedHeight(34)
    def strategy_selection(self):
        idx=self.strategy_tree.currentIndex(); return idx.data(Qt.ItemDataRole.UserRole) if idx.isValid() else None
    def _write_condition(self,path,identity,old,value,refresh=True):
        """把条件编辑按捕获的 path 写回；refresh=False 用于切换技能前的静默保存。"""
        if not self.selected: return
        path=tuple(path); row=self.selected[3].get(path[0]) if path else None
        if len(path)==2 and isinstance(row,dict):
            row=((row.get('group') or {}).get('steps') or {}).get(path[1])
        if not isinstance(row,dict): return
        strategies=copy.deepcopy(row.get('strategies') or {})
        try:
            if strategies[identity[0]]['conditions'][identity[1]]!=old: raise ValueError('条件已变化，请重新选择')
        except (KeyError,TypeError): raise ValueError('条件已变化，请重新选择')
        strategies[identity[0]]['conditions'][identity[1]]=value
        if refresh:
            self.save_strategies(strategies,path,identity)
        else:
            updated=replace_strategies(row,strategies)
            if len(path)==2:
                parent=self.selected[3][path[0]]; steps=copy.deepcopy(parent['group']['steps']); steps[path[1]]=updated
                updated=replace_group(parent,{},steps)
            self.checkpoint(); self.selected[3][path[0]]=updated
    def save_strategies(self,strategies,restore_row=None,restore_condition=None):
        path,row=self.selected_row()
        if not row: return
        updated=replace_strategies(row,strategies)
        if len(path)==2:
            parent=self.selected[3][path[0]]; steps=copy.deepcopy(parent['group']['steps']); steps[path[1]]=updated; updated=replace_group(parent,{},steps)
        self.checkpoint(); self.selected[3][path[0]]=updated
        self.refresh_rows(select_path=tuple(restore_row) if restore_row else tuple(path),restore_condition=restore_condition)
    def cdm_condition_entries(self):
        fields=self.latest_fields
        if not isinstance(fields,dict): return []
        rows=[]
        page=configured_cdm_page(fields,require_index_set=True)
        if page is None: return []
        configured=page[1]
        rows.extend(row for row in configured if isinstance(row,dict) and row.get('kind')=='cdm' and row.get('enabled') is True)
        names={}
        for row in getattr(self,'spellbook_rows',[]):
            if isinstance(row,dict) and type(row.get('spellID')) is int and row.get('name'):
                names[row['spellID']]=row['name']
        result=[]
        for row in rows:
            category=row.get('category',row.get('flags'))
            cooldown_id=row.get('cooldownID'); spell_id=row.get('spellID')
            if (type(category) is not int or category not in range(4) or type(cooldown_id) is not int
                    or cooldown_id<=0 or type(spell_id) is not int or spell_id<=0): continue
            result.append({'category':category,'cooldownID':cooldown_id,'spellID':spell_id,
                           'enabled':row.get('enabled') is True,'index':row.get('index'),
                           'name':row.get('name') or names.get(spell_id)})
        return result
    def add_condition(self,mode):
        path,row=self.selected_row()
        if not row: return
        chosen=self.strategy_selection(); strategies=copy.deepcopy(row.get('strategies') or {})
        try:
            sequence(strategies,8)
            if mode is None:
                if not chosen: raise ValueError('请选择条件组')
                si=chosen[0]; conditions=sequence(strategies[si]['conditions'],8)
                if len(conditions)>=8: raise ValueError('条件组最多 8 条')
            elif len(strategies)>=8: raise ValueError('最多 8 组策略')
            mode_name,class_token=self._condition_context()
            dialog=ConditionDialog(self,cdm_entries=self.cdm_condition_entries(),mode=mode_name,class_token=class_token,parent_spell_id=row.get('spellID'))
            if dialog.exec()!=dialog.DialogCode.Accepted: return
            if mode is None:
                condition_index=len(conditions)+1; conditions[condition_index]=dialog.result_condition; condition_path=(si,condition_index)
            else:
                strategy_index=len(strategies)+1; strategies[strategy_index]={'mode':mode,'conditions':{1:dialog.result_condition}}; condition_path=(strategy_index,1)
            self.save_strategies(strategies,tuple(path),condition_path)
        except (ValueError,TypeError,KeyError) as exc: QMessageBox.warning(self,'无法添加条件',str(exc))
    def edit_condition(self):
        path,row=self.selected_row(); chosen=self.strategy_selection()
        if not row or not chosen or len(chosen)!=2: return
        try:
            strategies=copy.deepcopy(row.get('strategies') or {}); condition=strategies[chosen[0]]['conditions'][chosen[1]]
            if not isinstance(condition,dict) or condition.get('kind') not in KINDS: raise ValueError('未知或旧版条件仅保留，不能在此编辑。')
            mode_name,class_token=self._condition_context()
            dialog=ConditionDialog(self,condition,cdm_entries=self.cdm_condition_entries(),mode=mode_name,class_token=class_token,parent_spell_id=row.get('spellID'))
            if dialog.exec()!=dialog.DialogCode.Accepted: return
            strategies[chosen[0]]['conditions'][chosen[1]]=dialog.result_condition; self.save_strategies(strategies,tuple(path),tuple(chosen))
        except (ValueError,TypeError,KeyError) as exc: QMessageBox.warning(self,'无法编辑条件',str(exc))
    def delete_condition(self):
        path,row=self.selected_row(); chosen=self.strategy_selection()
        if not row or not chosen: return
        try:
            strategies=copy.deepcopy(sequence(row.get('strategies') or {},8)); si=chosen[0]
            restore=None
            if len(chosen)==1: del strategies[si]
            else:
                conditions=sequence(strategies[si]['conditions'],8); del conditions[chosen[1]]
                if conditions:
                    strategies[si]['conditions']={i+1:v for i,v in enumerate(conditions.values())}
                    restore=(si,min(chosen[1],len(conditions)))
                else: del strategies[si]
            normalized={i+1:v for i,v in enumerate(strategies.values())}
            if restore and si!=restore[0]: restore=(si,restore[1])
            self.save_strategies(normalized,tuple(path),restore)
        except (ValueError,TypeError,KeyError) as exc: QMessageBox.warning(self,'无法删除策略',str(exc))
    def refresh_library(self):
        started=time.perf_counter()
        try: return self._refresh_library()
        finally: self.performance.record('TEK技能库刷新毫秒',(time.perf_counter()-started)*1000)
    def _refresh_library(self):
        if hasattr(self,'spellbook_catalogs') and hasattr(self,'library_status'):
            self._choose_spellbook_snapshot()
        previous=self.library.currentIndex().data(Qt.ItemDataRole.UserRole) if self.library.currentIndex().isValid() else None
        pos=self.library.verticalScrollBar().value()
        self.library_model.clear()
        selected_source=self.library_source.currentData() if hasattr(self,'library_source') else '全部'
        show_actions=self.browse in ('自动','全部') or (self.current_class is not None and self.browse==self.current_class)
        entries=[]
        if selected_source in ('全部','plan'):
            entries.extend({'kind':'spell','id':x['spellID'],'name':x['name'],'key':0,'source':'plan','addable':True} for x in plan_library(self.plans))
        observed=self.actions if show_actions else ()
        if show_actions and selected_source in ('全部','actionbar_spell','macro','item'):
            for action in observed:
                kind=action.get('kind')
                source='actionbar_spell' if kind=='spell' else kind
                # 动作栏技能分类同时展示动作栏技能与动作栏宏；独立「宏」分类仍可只看宏。
                if selected_source=='actionbar_spell':
                    if source not in ('actionbar_spell','macro'): continue
                elif selected_source not in ('全部',source): continue
                entry=dict(action); entry.update(source=source,addable=(kind!='item' or bool(self.selected and self.selected[0]=='增益与紧急')))
                entries.append(entry)
        if selected_source in ('全部','spellbook'):
            for row in self.spellbook_rows:
                if not isinstance(row,dict) or type(row.get('spellID')) is not int: continue
                learned=row.get('learned')
                state='已学' if learned is True else '未学' if learned is False else '已学状态未知'
                if row.get('itemType')=='FUTURE_SPELL': state='法术书未来条目 · '+state
                flags=[]
                if row.get('passive') is True: flags.append('被动')
                if row.get('lowRank') is True: flags.append('低级等级')
                if flags: state+=' · '+'/'.join(flags)
                entry={'kind':'spell','id':row['spellID'],'name':row.get('name'),'key':0,'source':'spellbook',
                    'learned':learned,'passive':row.get('passive'),'quality':row.get('quality'),
                    'skillLine':row.get('skillLine'),'itemType':row.get('itemType'),'state':state,
                    'addable':row.get('itemType')!='FUTURE_SPELL' and learned is True and row.get('passive') is not True}
                entries.append(entry)
        if selected_source in ('全部','aura','cdm'):
            wanted='aura' if selected_source=='aura' else 'cdm' if selected_source=='cdm' else None
            name_by_id={row.get('spellID'):row.get('name') for row in self.spellbook_rows if isinstance(row,dict) and row.get('name')}
            for resource in self.assets.manifest_entries:
                category=resource.get('category')
                if category not in ('aura','cdm') or (wanted and category!=wanted): continue
                spell_id=resource.get('objectID') if category=='aura' else resource.get('spellID')
                identity=(resource.get('cdmCategory'),resource.get('objectID'),resource.get('spellID')) if category=='cdm' else None
                entry={'kind':'spell','asset_kind':category,'id':spell_id or resource.get('objectID'),
                    'name':name_by_id.get(spell_id),'key':0,'source':category,'addable':False,
                    'resource':identity,'resource_quality':resource.get('quality')}
                entries.append(entry)
        for action in entries:
            source_label={'spellbook':'法术书','actionbar_spell':'动作栏','macro':'宏','item':'物品','plan':'方案','aura':'光环配置','cdm':'CDM'} .get(action.get('source'),action.get('source',''))
            details=[source_label]
            if action.get('state'): details.append(action['state'])
            if action.get('source') in ('aura','cdm'): details.append('资源目录 · '+str(action.get('resource_quality','UNKNOWN')))
            # 名称兜底：显式名 > 固化目录（旧 ID 反查）；不在显示层造新名。
            action_name=action.get('name')
            if not action_name or action_name=='名称未知':
                action_name=(get_spell_name_catalog().name_of(action.get('id')) if action.get('kind')!='item'
                             else '物品 '+str(action.get('id','—')))
            item=QStandardItem(f"{action_name or '名称未知'} · {action.get('id','—')} · {' / '.join(details)} · {key_label(action.get('key')) or '无绑定'}")
            item.setData(action,Qt.ItemDataRole.UserRole)
            icon_kind=action.get('asset_kind',action.get('kind'))
            if icon_kind=='cdm' and action.get('resource'):
                category,cooldown_id,spell_id=action['resource']; item.setIcon(self.assets.icon('cdm',cooldown_id,category,spell_id))
            else: item.setIcon(self.assets.icon(icon_kind,action.get('id')))
            self.library_model.appendRow(item)
            if isinstance(previous,dict) and (previous.get('kind'),previous.get('id'),previous.get('source'))==(action.get('kind'),action.get('id'),action.get('source')):
                index=self.proxy.mapFromSource(item.index())
                if index.isValid(): self.library.setCurrentIndex(index)
        def update_row_name(item):
            identity=item.data(Qt.ItemDataRole.UserRole+1)
            if (item.text().startswith('名称未知 / ') and isinstance(identity,(tuple,list))
                    and len(identity)==2 and identity[0] in ('spell','item')):
                name=self._display_skill_name({'spellID':identity[1],'kind':('item' if identity[0]=='item' else 'spell')})
                if name!='名称未知': item.setText(f'{name} / {identity[1]}')
            for child in range(item.rowCount()): update_row_name(item.child(child,0))
        for index in range(self.row_model.rowCount()): update_row_name(self.row_model.item(index,0))
        _,selected_row=self.selected_row()
        if selected_row: self.row_title.setText(str(self._display_skill_name(selected_row))+' · '+str(selected_row.get('spellID','—')))
        self.library.verticalScrollBar().setValue(pos)
    def on_spellbooks_ready(self,catalogs):
        self.spellbook_catalogs=list(catalogs) if isinstance(catalogs,list) else []
        # 法术书快照是另一路公开 spellID→名字来源：持续并入固化目录，
        # 让离开动作栏的旧等级 ID（含未来/低级等级名）在技能表显示与运行时解析中仍可反查。
        rows=[]
        for entry in self.spellbook_catalogs:
            if not isinstance(entry,dict): continue
            snapshot=entry.get('snapshot')
            if isinstance(snapshot,dict) and isinstance(snapshot.get('rows'),list):
                rows.extend(snapshot['rows'])
        if get_spell_name_catalog().observe_spellbook(rows):
            self._spell_name_dirty=True
        self._choose_spellbook_snapshot(); self.refresh_library()
    def on_manifest_loaded(self,path):
        self.settings.setValue('assets/manifest',path); self.settings.sync()
        self.refresh_library()
        self.statusBar().showMessage('已载入本插件公开资源目录；界面仅刷新资源列表和图标。',7000)
    def on_performance_ready(self,snapshots):
        entries=list(snapshots) if isinstance(snapshots,list) else []
        entries.sort(key=lambda item:item.get('modified',0),reverse=True)
        self.performance_snapshots=entries
        if entries:
            snapshot=entries[0].get('snapshot') or {}
            self.statusBar().showMessage('发现已保存性能快照：'+str(snapshot.get('mode','未知来源'))+' · Build '+str(snapshot.get('build','未知')),7000)
    def show_desktop_performance(self):
        snapshot=self.performance.snapshot(); counters=snapshot.get('counters',{})
        rate=snapshot.get('completeFrameRecognitionRate')
        lines=[f"运行时长：{snapshot.get('elapsedSeconds',0):.1f} 秒",
            f"TEF 采集帧测量 CPU：{_metric_text(snapshot.get('measuredCpuMilliseconds'))} 毫秒；单核当量：{_metric_text(snapshot.get('measuredCpuPercentSingleCore'))}%；Lua 内存：{_metric_text(snapshot.get('memoryKB'))} KB",
            f"Format 10 完整帧识别率：{'未采样' if rate is None else f'{rate*100:.2f}%'}（完整有效帧/截图次数）",
            f"完整帧：{counters.get('完整有效帧',0)} · 过期帧：{counters.get('过期帧',0)} · 重复心跳：{counters.get('重复心跳',0)}",
            f"采集后端：{snapshot.get('environment',{}).get('截图后端','未知')} · 桌面：{snapshot.get('environment',{}).get('桌面分辨率','未知')} · Windows DPI：{snapshot.get('environment',{}).get('Windows DPI','未知')}",
            f"CPU 统计：{snapshot.get('processStatistics','不可用')}，单核当量百分比（不是整机总占用）",
            '', '耗时与进程资源（毫秒/MiB/百分比）：']
        for name,metric in sorted(snapshot.get('metrics',{}).items()):
            lines.append('%s：样本 %s · P50 %s · P95 %s · 最大 %s' % (
                name,metric.get('样本数',0),_metric_text(metric.get('P50')),_metric_text(metric.get('P95')),_metric_text(metric.get('最大'))))
        dialog=QDialog(self); dialog.setWindowTitle('TEK 运行性能诊断'); dialog.resize(720,560)
        layout=QVBoxLayout(dialog); view=QPlainTextEdit(dialog); view.setReadOnly(True); view.setPlainText('\n'.join(lines)); layout.addWidget(view)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,dialog); buttons.rejected.connect(dialog.reject); buttons.accepted.connect(dialog.accept); layout.addWidget(buttons)
        dialog.exec()
    def show_performance_snapshot(self):
        entries=getattr(self,'performance_snapshots',[])
        if not entries:
            QMessageBox.information(self,'没有性能快照','请在游戏中运行 /tef10probe perf start，完成观察后运行 /tef10probe perf stop，再同步本插件数据。'); return
        snapshot=entries[0].get('snapshot') or {}
        lines=[f"来源：{snapshot.get('source','未知')} · {snapshot.get('mode','未知')}",
            f"客户端：{snapshot.get('product','未知')} / {snapshot.get('version','未知')} / Build {snapshot.get('build','未知')}",
            f"采样时长：{snapshot.get('elapsedSeconds','未知')} 秒",'', '模块耗时（毫秒）：']
        for name,metric in sorted((snapshot.get('metrics') or {}).items()):
            lines.append('%s：样本 %s · 平均 %.3f · P95 %.3f · 最大 %.3f' % (
                name,metric.get('count',0),metric.get('average',0),metric.get('p95') or 0,metric.get('maximum',0)))
        lines.extend(['','计数：'])
        for name,count in sorted((snapshot.get('counters') or {}).items()): lines.append(f'{name}：{count}')
        dialog=QDialog(self); dialog.setWindowTitle('只读性能快照'); dialog.resize(680,520)
        layout=QVBoxLayout(dialog); view=QPlainTextEdit(dialog); view.setReadOnly(True); view.setPlainText('\n'.join(lines)); layout.addWidget(view)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,dialog); buttons.rejected.connect(dialog.reject); buttons.accepted.connect(dialog.accept); layout.addWidget(buttons)
        dialog.exec()
    def _choose_spellbook_snapshot(self):
        wanted=(self.current_class or self.historical_class) if self.browse=='自动' else None if self.browse=='全部' else self.browse
        candidates=[entry for entry in self.spellbook_catalogs if isinstance(entry,dict)
            and isinstance(entry.get('snapshot'),dict)
            and (self.browse=='全部' or (wanted is not None and entry['snapshot'].get('class')==wanted))]
        candidates.sort(key=lambda entry:entry.get('modified',0),reverse=True)
        if self.browse=='全部': self.spellbook_rows=[row for entry in candidates for row in entry['snapshot'].get('rows',[])]
        elif candidates:
            self.spellbook_snapshot=candidates[0]['snapshot']; self.spellbook_rows=list(self.spellbook_snapshot.get('rows',[]))
        else:
            self.spellbook_snapshot=None; self.spellbook_rows=[]
        if self.browse=='全部': self.spellbook_snapshot=candidates[0]['snapshot'] if candidates else None
        snapshot=self.spellbook_snapshot
        if snapshot:
            character=snapshot.get('character') or {}; who=character.get('name','角色未知')
            if character.get('realm'): who+='-'+character['realm']
            timestamp=snapshot.get('capturedAt')
            saved=datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M') if type(timestamp) in (int,float) and timestamp>0 else '时间未知'
            mode='当前公开职业相符；角色身份未提供' if self.current_class==snapshot.get('class') else '历史职业快照'
            self.library_status.setText(f"法术书快照：{who} · {snapshot.get('class')} · {snapshot.get('status')} · {saved} · {mode}（非实时；游戏重载后更新）")
        else:
            self.library_status.setText('法术书快照：该职业尚未同步；游戏中重载后再同步。')
    def _skill_attribute_catalog(self,class_token):
        """只用同一 Forever 产品、Build、职业的本插件公开法术书快照。"""
        from spellbook_attributes import attribute_catalog
        catalog,self.skill_attribute_diagnostics=attribute_catalog(
            getattr(self.assets,'local_identity',None),class_token,getattr(self,'spellbook_catalogs',[]))
        return catalog
    def _decorate_observation(self,result):
        """将本地属性快照作为独立元数据附加；不修改观察器收到的 AP 帧。"""
        if not isinstance(result,tuple) or len(result)!=3 or result[0] not in ('VALID','OBSERVING') or not isinstance(result[2],dict):
            return result
        token=public_class(result[0],result[2])
        catalog=self._skill_attribute_catalog(token)
        fields=dict(result[2]); fields['技能属性目录']=catalog
        fields['法术书属性诊断']=self.skill_attribute_diagnostics
        # 实时动作图标页仅用于图标显示，不参与技能资格、冷却或派发判断。
        if '动作图标目录' in fields:
            self.assets.apply_live_icons(fields['动作图标目录'])
        return result[0],result[1],fields
    def _latest_observation(self):
        return self._decorate_observation(self.observer.latest) if self.observer else None
    def on_resource_sync_progress(self,phase,done,total,message):
        progress=self.resource_progress
        if progress is None: return
        percent=0 if total<=0 else int(max(0,min(100,done*100/total)))
        progress.setValue(percent); progress.setLabelText(f"{phase}：{done}/{total}\n{message}")
    def on_resource_sync_failed(self,reason):
        if self.resource_progress:
            self.resource_progress.hide();self.resource_progress.deleteLater();self.resource_progress=None
        self.statusBar().showMessage('图标同步失败，可重新同步；原因：'+str(reason),15000)
    def on_resource_sync_finished(self,result):
        if self.resource_progress:
            self.resource_progress.setValue(100); self.resource_progress.hide(); self.resource_progress.deleteLater(); self.resource_progress=None
        if not isinstance(result,dict): self.statusBar().showMessage('资源同步结束，但结果结构无效。',8000); return
        failed=len(result.get('failed',{})) if isinstance(result.get('failed'),dict) else 0
        if result.get('stale'):message='旧目录的同步任务已结束；未将结果应用到当前Build，请重新同步。'
        elif result.get('cancelled'): message='资源同步已取消；已完成项保留在本地缓存。'
        else: message=f"资源同步完成：缓存命中 {result.get('cached',0)}，新转换 {result.get('converted',0)}，重复图像 {result.get('deduplicated',0)}，失败 {failed}。"
        self.statusBar().showMessage(message,12000)
    def show_icon_health(self):
        health=self.assets.icon_health()
        mapping=health.get('mapping',{}); live=health.get('live',{})
        lines=[f"资源索引状态：{getattr(self.assets,'resource_index_status','未知')}",
            f"当前缓存目录：{self.assets.cache}",
            f"清单/本地映射：可直接显示 {mapping.get('ready',0)} / 共 {mapping.get('total',0)}（缺哈希索引 {mapping.get('missing_index',0)}，缺 PNG {mapping.get('missing_png',0)}，无映射 {mapping.get('no_mapping',0)}）",
            f"实时动作图标：可直接显示 {live.get('ready',0)} / 共 {live.get('total',0)}（缺哈希索引 {live.get('missing_index',0)}，缺 PNG {live.get('missing_png',0)}）"]
        samples=(mapping.get('samples') or [])+(live.get('samples') or [])
        if samples:
            lines.extend(['','缺失样例（最多 20 条）：'])
            for item in samples: lines.append(f"{item.get('key')} → FileDataID {item.get('fileDataID')} · {item.get('reason')}")
        else: lines.extend(['','当前映射与实时动作图标均能解析到缓存 PNG。'])
        lines.extend(['','说明：缺哈希索引 / 缺 PNG 可用「同步缺失图标资源」补齐；无映射需游戏内重新加载插件后再同步清单。'])
        dialog=QDialog(self); dialog.setWindowTitle('图标资源自检'); dialog.resize(760,520)
        layout=QVBoxLayout(dialog); view=QPlainTextEdit(dialog); view.setReadOnly(True); view.setPlainText('\n'.join(lines)); layout.addWidget(view)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,dialog); buttons.rejected.connect(dialog.reject); buttons.accepted.connect(dialog.accept); layout.addWidget(buttons)
        dialog.exec()
    def update_icons(self):
        for i in range(self.library_model.rowCount()):
            item=self.library_model.item(i); action=item.data(Qt.ItemDataRole.UserRole)
            if isinstance(action,dict):
                icon_kind=action.get('asset_kind',action.get('kind'))
                if icon_kind=='cdm' and action.get('resource'):
                    category,cooldown_id,spell_id=action['resource']; item.setIcon(self.assets.icon('cdm',cooldown_id,category,spell_id))
                else: item.setIcon(self.assets.icon(icon_kind,action.get('id')))
        def update_item(item):
            identity=item.data(Qt.ItemDataRole.UserRole+1)
            if isinstance(identity,(tuple,list)) and len(identity)==2: item.setIcon(self.assets.icon(identity[0],identity[1]))
            for child in range(item.rowCount()): update_item(item.child(child,0))
        for i in range(self.row_model.rowCount()): update_item(self.row_model.item(i,0))
        self.statusBar().showMessage('本地资源已更新',4000)
    def queue_icon_refresh(self):
        if not self.icon_timer.isActive(): self.icon_timer.start(50)
    def add_library_skill(self,index):
        action=index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(action,dict): return
        if action.get('source') in ('aura','cdm'):
            self.statusBar().showMessage('光环与 CDM 目录用于身份和图标查找；请从法术书或动作栏选择可施放技能。',7000); return
        if action.get('kind')=='item':
            if not self.selected or self.selected[0]!='增益与紧急':
                QMessageBox.warning(self,'无法添加','物品条目仅支持加入增益与紧急方案，请先选择对应职业的增益方案。'); return
            self.add_skill(action.get('id'),action.get('name'),'item'); return
        if action.get('source')=='spellbook' and action.get('learned') is not True:
            self.statusBar().showMessage('该法术书条目的公开已学状态不是“是”，没有加入方案。',6000); return
        if action.get('source')=='spellbook' and action.get('passive') is True:
            self.statusBar().showMessage('被动法术保留在目录中，不加入主动施放方案。',6000); return
        if action.get('source')=='spellbook' and action.get('itemType')=='FUTURE_SPELL':
            self.statusBar().showMessage('未来法术条目仅供查阅，不加入方案。',6000); return
        self.add_skill(action.get('id'),action.get('name'))
    def add_id(self):
        if not self.selected: return
        sid,ok=QInputDialog.getInt(self,'添加技能','输入精确技能 ID：',1,1,16777215)
        if ok: self.add_skill(sid,None)
    def add_skill(self,sid,name,action_kind='spell'):
        if action_kind not in ('spell','item'): return
        if not self.selected or type(sid) is not int or sid<=0 or sid==7268: return
        try:
            plan_kind,cls,scene,rows=self.selected; path,parent=self.selected_row()
            if action_kind=='item' and plan_kind!='增益与紧急':
                raise ValueError('物品条目仅支持增益与紧急方案。')
            new_path=None
            if path and len(path)==2: parent=rows.get(path[0])
            if isinstance(parent,dict) and isinstance(parent.get('group'),dict):
                if action_kind=='item': raise ValueError('物品条目仅支持增益与紧急方案。')
                if not name: raise ValueError('组内技能需要可确认的名称，请从动作目录选择。')
                steps=copy.deepcopy(sequence(parent['group'].get('steps'),36))
                if len(steps)>=36: raise ValueError('技能组最多 36 步')
                steps[len(steps)+1]={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
                changed=replace_group(parent,{},steps); self.checkpoint(); rows[path[0]]=changed; new_path=(path[0],len(steps))
            else:
                sequence(rows,16)
                if len(rows)>=16: raise ValueError('方案最多 16 项')
                if plan_kind=='增益与紧急':
                    if action_kind=='item':
                        if any(isinstance(existing,dict) and existing.get('kind')=='item' and existing.get('spellID')==sid for existing in rows.values()):
                            raise ValueError('增益与紧急不支持重复物品 ID。')
                        if sid==7268: raise ValueError('该物品 ID 不可用于方案。')
                        row={'kind':'item','spellID':sid,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'usable','value':True}}}}}
                        if name and name!='名称未知': row['name']=name
                    else:
                        if any(isinstance(existing,dict) and existing.get('kind','spell')!='item' and existing.get('spellID')==sid for existing in rows.values()): raise ValueError('增益与紧急不支持重复技能 ID。')
                        if sid==7268: raise ValueError('该技能 ID 不可用于方案。')
                        condition={'kind':'lossOfControl','control':'stun','value':True} if sid==1259718 else {'kind':'cdmBuff','value':False,'spellID':sid}
                        row={'spellID':sid,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
                elif plan_kind=='列表循环':
                    if not name:
                        name,ok=QInputDialog.getText(self,'技能名称','输入显示名称：')
                        if not ok: return
                    if not name or len(name.encode('utf8'))>128 or any(ord(c)<32 or c=='|' for c in name): raise ValueError('技能名称无效')
                    row={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
                else: row={'spellID':sid,'enabled':True}
                self.checkpoint(); rows[len(rows)+1]=row; new_path=(len(rows),)
            self.refresh_rows(select_path=new_path); self.statusBar().showMessage('草稿未保存',5000)
        except (ValueError,TypeError,KeyError) as e: QMessageBox.warning(self,'无法添加',str(e))
    def add_group(self):
        path,row=self.selected_row()
        if not self.selected or self.selected[0]=='增益与紧急' or not row or row.get('group') or len(path)!=1: return
        try:
            rows=self.selected[3]; sequence(rows,16)
            if len(rows)>=16: raise ValueError('方案最多 16 项')
            sid=row.get('spellID'); name=row.get('name') or '名称未知'
            if type(sid) is not int or sid<1: raise ValueError('首步技能身份未知')
            step={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
            group={'name':'新技能组','rounds':1,'steps':{1:step}}
            parent={'spellID':sid,'enabled':True,'group':group}
            if self.selected[0]=='列表循环': parent.update(name='新技能组',matchIDs={1:sid},repeatCount=1,usagePolicy='always')
            self.checkpoint(); rows[len(rows)+1]=parent; self.refresh_rows(select_path=(len(rows),))
        except (ValueError,TypeError) as e: QMessageBox.warning(self,'无法新建技能组',str(e))
    def copy_row(self):
        path,row=self.selected_row()
        if not self.selected or not row or len(path)!=1: return
        try:
            rows=sequence(self.selected[3],16)
            if len(rows)>=16: raise ValueError('方案最多 16 项')
            if self.selected[0]=='增益与紧急': raise ValueError('增益与紧急不支持复制同一技能。')
            self.checkpoint(); rows[len(rows)+1]=copy.deepcopy(row); self.refresh_rows(select_path=(len(rows),))
        except ValueError as e: QMessageBox.warning(self,'无法复制',str(e))
    def delete_row(self):
        path,row=self.selected_row()
        if not self.selected or not row: return
        try:
            rows=self.selected[3]
            if len(path)==2:
                parent=rows[path[0]]; steps=sequence(parent['group']['steps'],36)
                if len(steps)<=1: raise ValueError('技能组至少保留一步')
                new={i+1:copy.deepcopy(v) for i,(k,v) in enumerate((k,v) for k,v in steps.items() if k!=path[1])}
                changed=replace_group(parent,{},new); self.checkpoint(); rows[path[0]]=changed
                target_path=(path[0],min(path[1],len(new)))
            else:
                sequence(rows,16); new=[v for k,v in rows.items() if k!=path[0]]; self.checkpoint(); rows.clear(); rows.update({i+1:v for i,v in enumerate(new)})
                target_path=(min(path[0],len(new)),) if new else None
            self.refresh_rows(select_path=target_path)
        except (ValueError,KeyError,TypeError) as e: QMessageBox.warning(self,'无法删除',str(e))
    def move_row(self,delta):
        path,row=self.selected_row()
        if not self.selected or not row: return
        try:
            rows=self.selected[3]; source=sequence(rows,16) if len(path)==1 else copy.deepcopy(sequence(rows[path[0]]['group']['steps'],36))
            idx=path[-1]; other=idx+delta
            if other not in source: return
            if len(path)==1: self.checkpoint(); source[idx],source[other]=source[other],source[idx]
            else:
                source[idx],source[other]=source[other],source[idx]; changed=replace_group(rows[path[0]],{},source); self.checkpoint(); rows[path[0]]=changed
            self.refresh_rows(select_path=(other,) if len(path)==1 else (path[0],other))
        except (ValueError,KeyError,TypeError) as e: QMessageBox.warning(self,'无法排序',str(e))
    def reorder_path(self,source,dest,after):
        if not self.selected or not source or not dest or len(source)!=len(dest) or source[:-1]!=dest[:-1] or len(source)>2: return False
        try:
            rows=self.selected[3]
            original=sequence(rows,16) if len(source)==1 else sequence(rows[source[0]]['group']['steps'],36)
            start,end=source[-1],dest[-1]
            if type(start) is not int or type(end) is not int or start not in original or end not in original: return False
            values=list(original.values()); value=values.pop(start-1); target=end-1+(1 if after else 0)
            if start-1<target: target-=1
            values.insert(target,value); reordered={i+1:v for i,v in enumerate(values)}
            if reordered==original: return False
            if len(source)==1: self.checkpoint(); rows.clear(); rows.update(reordered)
            else:
                updated=replace_group(rows[source[0]],{},reordered); self.checkpoint(); rows[source[0]]=updated
            self.refresh_rows(select_path=(target+1,) if len(source)==1 else (source[0],target+1)); self.statusBar().showMessage('草稿未保存',5000); return True
        except (ValueError,KeyError,TypeError) as e: QMessageBox.warning(self,'无法排序',str(e)); return False
    def _focus_disarms(self,old,new):
        # APL 优先级派发可以在 Qt 后台保持待命；每次输入仍由 InputProtection 要求游戏处于前台。
        # 列表循环保留原有焦点停止行为。
        if self.dispatch_kind=='sequence' and self.priority_active and new is not None and new.window() is self:
            self.pause_priority('工作台获得焦点')
    def start_protection(self):
        try:
            if self.protection is None: self.protection=InputProtection()
            ok=self.protection.start()
            self.protection_label.setText('输入保护：等待采集新帧' if ok else '输入保护：监控未就绪或启动失败')
            if not ok: self.protection.stop()
        except Exception as exc: self.protection_label.setText('输入保护启动失败：'+str(exc))
    def stop_protection(self):
        self.stop_maintenance('输入保护停止')
        self.stop_priority('输入保护停止')
        if self.protection is None: return
        ok,reason=self.protection.stop(); self.protection_label.setText('输入保护：'+reason)
        if not ok: QMessageBox.warning(self,'不能停止检测',reason)
    def arm_maintenance(self):
        try:
            selected_class=(self.selected[1].split(':')[0] if self.selected and isinstance(self.selected[1],str) else None)
            if (not self.selected or self.selected[0]!='增益与紧急'
                    or selected_class not in MAINTENANCE_SUPPORTED_CLASSES
                    or self.current_class!=selected_class):
                raise ValueError('增益维护仅支持与实时职业一致的增益方案；请选择当前职业的增益方案启动')
            if self.maintenance_journal.exists(): raise ValueError('存在输入结果未知的待核查尝试；请先检查日志并手动解除锁定')
            if self.maintenance_active: raise ValueError('持续增益维护已经启动；请使用工作台开关停止')
            if self.priority_active or self.priority_run.phase=='ARMED': raise ValueError('请先停止优先级或列表派发')
            if self.workspace.error or self.workspace.dirty or not isinstance(self.workspace.saved,dict): raise ValueError('请先保存工作区草稿')
            saved=(self.workspace.saved.get('maintenance') or {}).get(selected_class)
            current=(self.workspace.data or {}).get('maintenance',{}).get(selected_class) if isinstance(self.workspace.data,dict) else None
            if saved!=current: raise ValueError('增益草稿有未保存修改')
            if self.maintenance_run.attempted: self.maintenance_run=SingleAttempt()
            configured=configured_maintenance(current)
            if not self.maintenance_run.arm(configured,selected_class): raise ValueError(self.maintenance_run.reason)
            if self.maintenance_lease is None: self.maintenance_lease=MaintenanceLease()
            if not self.maintenance_lease.acquire(): raise ValueError('另一实验实例已启用增益输入')
            self.maintenance_audit=self._session_log(self.root/'maintenance-audit')
            if not self.maintenance_audit.write('maintenance_armed',class_token=selected_class,mode='continuous_manual_exact_receipts',rows=len(configured['rows'])):
                raise ValueError('审计日志不可写')
            if self.protection is None: self.protection=InputProtection()
            if not self.protection.start():
                self.protection.stop(); raise ValueError('输入监控启动失败')
            self.maintenance_config=copy.deepcopy(current)
            self.cast_history.begin_runtime(selected_class)
            self.maintenance_active=True; self.maintenance_receipt=ReceiptMatcher()
            self.maintenance_request_id=uuid.uuid4().hex; self.maintenance_receipt_epoch=None
            self.maintenance_receipt_state=None; self.maintenance_input_sent=False; self.maintenance_retry_at=None
            if self.observer and (not self.observer.thread or not self.observer.thread.is_alive()): self.observer.start()
            self.maintenance_last_block=None
            self.maintenance_audit.write('maintenance_ready')
            self.maintenance_status.setText('增益维护：已手动启动持续评估；按列表顺序等待首个明确满足的条目')
            self.sync_dispatch_toggle()
        except (ValueError,TypeError,RuntimeError) as exc:
            if self.maintenance_audit: self.maintenance_audit.write('maintenance_start_failed',reason=str(exc))
            self.maintenance_active=False; self.maintenance_run.stop(); self.maintenance_config=None
            if self.maintenance_lease and not self.maintenance_run.attempted: self.maintenance_lease.close()
            self.maintenance_status.setText('增益任务未启用：'+str(exc))
            self.sync_dispatch_toggle()
    def arm_priority_once(self):
        try:
            if self.priority_active: raise ValueError('优先级派发已经启动')
            self.dispatch_kind='priority'
            if self.maintenance_journal.exists(): raise ValueError('存在输入结果未知的待核查尝试；请先检查日志并人工解除锁定')
            if self.workspace.error or self.workspace.dirty or not isinstance(self.workspace.saved,dict): raise ValueError('请先保存工作区草稿，再启动优先级派发')
            if not self.selected or self.selected[0]!='优先级推荐': raise ValueError('请先选择优先级推荐方案')
            _,class_ref,scene,rows=self.selected; class_token=class_ref.split(':')[0]
            if self.current_class!=class_token: raise ValueError('实时职业与当前优先级方案职业不一致')
            custom=((self.workspace.saved.get('apl') or {}).get('custom') or {})
            saved_rows=(custom.get(class_token) or {}).get(scene)
            if saved_rows!=rows: raise ValueError('当前优先级方案与已保存配置不一致')
            resume_paused=(self.priority_paused_config==(class_token,scene,rows))
            enabled=((self.workspace.saved.get('enabledPlans') or {}).get('apl') or {})
            selected=(self.workspace.saved.get('selectedPlans') or {}).get('apl','single')
            if enabled.get(scene,scene=='single') is not True or selected!=scene: raise ValueError('请先启用并设为当前使用的优先级方案')
            if self.maintenance_run.phase=='ARMED' or self.priority_active or self.priority_run.phase=='ARMED': raise ValueError('已有实验正在等待输入')
            if resume_paused and self.priority_group_run is not None and self.priority_group_run.session_review_required:
                answer=QMessageBox.question(self,'核查技能组目标上下文',
                    'Format 10 会话已变化，断线期间可能发生目标切换。确认已核查当前目标，并继续保留的技能组步骤？',
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes: return
                if not self.priority_group_run.resume(self.latest_fields,acknowledge_session_change=True):
                    raise ValueError(self.priority_group_run.reason)
            elif resume_paused and self.priority_group_run is not None and self.priority_group_run.phase=='PAUSED':
                if not self.priority_group_run.resume(): raise ValueError(self.priority_group_run.reason)
            self.priority_run=SingleAttempt()
            self._reset_preemption_session()
            if not self.priority_run.arm_priority(rows,class_token): raise ValueError(self.priority_run.reason)
            if self.maintenance_lease is None: self.maintenance_lease=MaintenanceLease()
            if not self.maintenance_lease.acquire(): raise ValueError('另一实验实例已启用输入派发')
            self.priority_audit=self._session_log(self.root/'priority-audit')
            if not self.priority_audit.write('priority_armed',class_token=class_token,scene=scene,mode='continuous_priority_reevaluation'):
                raise ValueError('优先级审计日志不可写')
            if self.protection is None: self.protection=InputProtection()
            if not self.protection.start():
                self.protection.stop(); raise ValueError('输入监控启动失败')
            self.priority_config=(class_token,scene,copy.deepcopy(rows),class_ref)
            if not resume_paused: self.cast_history.begin_runtime(class_token)
            self.dispatch_kind='priority'; self.sequence_run.stop('优先级方案运行中')
            self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
            self.priority_receipt_epoch=None; self.priority_receipt_state=None; self.priority_input_sent=False
            if not resume_paused: self.priority_usage_counts={}
            self.priority_row_index=None
            if not resume_paused:
                self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
                self.priority_trigger_policy=TriggerPolicyState(); self.priority_pending_trigger=None
            else:
                self.priority_group_step_index=None
            if not resume_paused:
                self.priority_group_consumed=set(); self.priority_group_consumed_target=None
                self.priority_combat_state=None; self.priority_combat_session=None
                self.priority_target_generation=None; self.priority_target_change_pending=None
                self.priority_target_rebase_pending=False
            self.priority_active=True; self.priority_retry_at=None
            if self.observer and (not self.observer.thread or not self.observer.thread.is_alive()): self.observer.start()
            self.priority_paused_config=None; self.priority_paused_reason=None
            self.priority_last_block=None; self.priority_audit.write('priority_resumed' if resume_paused else 'priority_ready')
            self.priority_status.setText(('优先级派发：已继续；运行历史与技能组进度已保留' if resume_paused else
                '优先级派发：已手动启动连续评估；等待游戏门禁、APL策略与魔兽前台'))
            self._try_start_maintenance_layer(class_token)
            self.sync_dispatch_toggle()
        except (ValueError,TypeError,RuntimeError) as exc:
            if self.priority_audit: self.priority_audit.write('priority_start_failed',reason=str(exc))
            if locals().get('resume_paused') is False: self.priority_paused_config=None; self.priority_paused_reason=None
            elif locals().get('resume_paused') is True:
                self.priority_paused_config=(class_token,scene,copy.deepcopy(rows))
                self.priority_paused_reason='继续失败；原运行状态仍保留'
            self.priority_active=False; self.priority_run.stop(); self.priority_config=None
            if locals().get('resume_paused') is True and self.priority_group_run is not None:
                self.priority_group_run.pause('继续失败；保留技能组进度')
            if self.maintenance_lease and not self.priority_run.attempted: self.maintenance_lease.close()
            self.priority_status.setText('优先级派发未启动：'+str(exc))
            self.sync_dispatch_toggle()
    def arm_sequence(self):
        try:
            if self.maintenance_journal.exists(): raise ValueError('存在输入结果未知的待核查尝试；请先检查日志并手动解除锁定')
            if self.priority_active: raise ValueError('已有派发运行正在启动')
            self.dispatch_kind='sequence'
            if self.workspace.error or self.workspace.dirty or not isinstance(self.workspace.saved,dict): raise ValueError('请先保存工作区草稿，再启动列表循环')
            if not self.selected or self.selected[0]!='列表循环': raise ValueError('请先选择列表循环方案')
            _,class_ref,scene,rows=self.selected; class_token=class_ref.split(':')[0]
            if self.current_class!=class_token: raise ValueError('实时职业与当前列表方案职业不一致')
            saved_rows=((self.workspace.saved.get('classProfiles') or {}).get(class_ref) or {}).get(scene)
            if saved_rows!=rows: raise ValueError('当前列表循环与已保存配置不一致')
            enabled=((self.workspace.saved.get('enabledPlans') or {}).get('manual') or {})
            selected=(self.workspace.saved.get('selectedPlans') or {}).get('manual','single')
            if enabled.get(scene,scene=='single') is not True or selected!=scene: raise ValueError('请先启用并设为当前使用的列表循环方案')
            if self.maintenance_run.phase=='ARMED' or self.priority_active or self.priority_run.phase=='ARMED': raise ValueError('已有实验正在等待输入')
            mode=self._read_loop_mode(self.workspace.saved)
            resume_sequence=(self.sequence_paused_config==(class_token,scene,rows,class_ref,mode))
            if resume_sequence:
                if self.sequence_run.session_review_required:
                    answer=QMessageBox.question(self,'核查列表目标上下文',
                        'Format 10 会话已变化，断线期间可能发生目标切换。确认已核查当前目标，并继续保留的列表步骤？',
                        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                    if answer!=QMessageBox.StandardButton.Yes: return
                    if not self.sequence_run.resume(self.latest_fields,acknowledge_session_change=True):
                        raise ValueError(self.sequence_run.reason)
                elif not self.sequence_run.resume():
                    raise ValueError('当前列表进度不能继续；请显式重置或重新启动')
            else:
                self.sequence_run=ListLoopRun()
                if not self.sequence_run.arm(rows,mode): raise ValueError(self.sequence_run.reason)
            self.sequence_config_mode=mode
            self.priority_run=SingleAttempt()
            if self.maintenance_lease is None: self.maintenance_lease=MaintenanceLease()
            if not self.maintenance_lease.acquire(): raise ValueError('另一实验实例已启用输入派发')
            self.priority_audit=self._session_log(self.root/'list-audit')
            if not self.priority_audit.write('list_armed',class_token=class_token,scene=scene,mode=mode,
                    note='仅支持已迁移的平铺法术步骤；技能组等未迁移语义会明确阻断'):
                raise ValueError('列表循环审计日志不可写')
            if self.protection is None: self.protection=InputProtection()
            if not self.protection.start():
                self.protection.stop(); raise ValueError('输入监控启动失败')
            self.priority_config=(class_token,scene,copy.deepcopy(rows),class_ref)
            if not resume_sequence: self.cast_history.begin_runtime(class_token)
            self.dispatch_kind='sequence'; self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
            self.priority_receipt_epoch=None; self.priority_receipt_state=None; self.priority_input_sent=False
            self.priority_usage_counts={}; self.priority_row_index=None; self.priority_retry_at=None
            self.priority_combat_state=None; self.priority_combat_session=None; self.priority_active=True
            self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
            self.priority_paused_config=None; self.priority_paused_reason=None
            self.sequence_paused_config=None; self.sequence_paused_reason=None
            if self.observer and (not self.observer.thread or not self.observer.thread.is_alive()): self.observer.start()
            self.sequence_last_block=None; self.priority_audit.write('list_resumed' if resume_sequence else 'list_ready')
            self.sequence_status.setText(('列表循环派发：已继续；当前步骤、重复数和额度已保留' if resume_sequence else
                '列表循环派发：已手动启动；等待游戏门禁、当前步骤策略与输入保护'))
            self._try_start_maintenance_layer(class_token)
            self.sync_dispatch_toggle()
        except (ValueError,TypeError,RuntimeError) as exc:
            if self.priority_audit and self.dispatch_kind=='sequence': self.priority_audit.write('list_start_failed',reason=str(exc))
            self.priority_active=False
            if locals().get('resume_sequence') is not True: self.sequence_run.stop('启动失败')
            else:
                self.sequence_run.pause('继续失败；保留列表进度')
                self.sequence_paused_config=(class_token,scene,copy.deepcopy(rows),class_ref,mode)
            self.priority_run.stop(); self.priority_config=None
            if self.maintenance_lease and not self.priority_run.attempted: self.maintenance_lease.close()
            self.sequence_status.setText('列表循环未启动：'+str(exc))
            self.sync_dispatch_toggle()
    @staticmethod
    def _keep_pause_reason(reason):
        """用户主动意图、运行模式、配置前提变化与正常观察生命周期造成的暂停不视为“问题”。

        这些是保持派发正确性所必需的停止：用户手动停止/暂停、自动启停的脱战节奏、
        用户改动方案或职业导致旧配置不可再用、工作台关闭等。其余“因为某个原因”
        的自动暂停/停止一律按问题处理——只记录，不打断派发。
        """
        text=str(reason)
        return text.startswith((
            '手动暂停','手动停止','自动模式：','工作台获得焦点','工作台关闭',
            'AP 观察停止','保存工作区','继续失败','列表循环方式已修改','运行模式',
            '用户结束运行意图','用户重置运行进度','从工作台开关停止','输入保护停止',
            'HUD 单发完成','已确认的实时职业变化','已保存的活动方案变化',
            '已保存的列表循环活动方案变化','实时职业身份变化或未知','增益配置已修改',
        ))
    @staticmethod
    def _problem_pause_reason(reason):
        """实验口径：程序/记录/回执/审计类问题只记录，不自动暂停或停止派发。

        目的是任何“因为某个问题原因”都不打断用户派发；用户主动停止/暂停、
        运行模式与配置前提变化由 _keep_pause_reason 排除，不受此处影响。
        """
        text=str(reason)
        return any(token in text for token in (
            '内部异常','输入结果未知','回执未确认','输入器未调用','无法安全结清',
            '持久记录无法安全结清','输入或审计状态持久记录失败','记录写入失败',
            '日志写入失败','审计日志不可用','审计记录失败','诊断日志不可用',
            'AP 会话变化','目标变化','无法重建','无法重新建立','无法安全重建',
            '待人工核查','结果未知','无法安全保存','无法安全记录','无法安全记录优先级触发额度',
            '目标上下文待人工核查','无法归因','无法关联','回执无法关联','不可归因',
            '状态变化','已由用户核查解除','无法安全结清','未决','保留待核查',
            '写入失败','不可用','无法安全记录'))
    def _problem_pause_suppressed(self,reason):
        if self.app_settings.get('continue_dispatch_on_problem',True) is not True: return False
        if self._keep_pause_reason(reason): return False
        return self._problem_pause_reason(reason)
    def _continue_after_dispatch_problem(self,reason):
        """按已确认口径：问题独立记录并继续；不把未知输入伪装成成功。"""
        was_active=bool(self.priority_active or self.priority_run.phase in ('ARMED','LOCKED')
                        or self.priority_run.attempted)
        if not was_active: return False
        text=str(reason); kind=self.dispatch_kind
        unresolved=bool(self.priority_run.attempted or self.maintenance_journal.exists()
                        or self.priority_receipt.state=='PENDING')
        try:
            self.issue_collector.ingest({'event':'dispatch_problem_continued',
                'reason':text,'unresolved':unresolved},self.issue_context())
        except Exception: pass
        if (self.priority_audit and not getattr(self.priority_audit,'error',False)
                and not getattr(self.priority_audit,'stopped',False)):
            self.priority_audit.write(('priority' if kind=='priority' else 'list')+'_problem_continued',
                reason=text,unresolved=unresolved,
                note='问题已独立记录；运行意图保持，旧输入不推断成功，从下一轮按实时条件继续')
        deferred=False
        if unresolved:
            try: deferred=self.defer_accepted_attempt(self.priority_run,self.priority_audit,
                self.priority_request_id,'priority' if kind=='priority' else 'list',text)
            except Exception: deferred=False
            if self.priority_group_run is not None:
                restart=getattr(self.priority_group_run,'restart_group',None)
                if callable(restart):
                    try: restart('问题后继续：技能组从头重来，不结算父额度')
                    except Exception: pass
        self.priority_input_sent=False
        self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
        self.priority_receipt_epoch=None; self.priority_receipt_state=None
        self.priority_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
        self.priority_run=SingleAttempt()
        if kind=='priority' and self.priority_config:
            try: self.priority_run.arm_priority(self.priority_config[2],self.priority_config[0])
            except Exception: self.priority_run.stop()
        else:
            self.priority_run.stop()
        self.priority_active=True
        label=self.sequence_status if kind=='sequence' else self.priority_status
        prefix='列表循环' if kind=='sequence' else '优先级派发'
        label.setText(prefix+'：问题已记录，未暂停；'+
            ('旧输入结果仍未知且不推断成功，' if unresolved else '')+
            ('未决事实独立留证，' if deferred else '')+
            '从下一轮按实时条件继续')
        self.sync_dispatch_toggle()
        return True
    def pause_priority(self,reason='手动暂停'):
        """暂停派发并保留相同配置下的额度、成功历史与技能组游标。"""
        if self._problem_pause_suppressed(reason) and self._continue_after_dispatch_problem(reason): return False
        self._release_predispatch('暂停时预派发按键未取得精确回执：'+str(reason))
        self.hud_single_shot=False
        kind=self.dispatch_kind
        if not self.priority_active and self.priority_run.phase not in ('ARMED','LOCKED') and not self.priority_run.attempted: return False
        self.priority_active=False
        self.maintenance_layer_pending_start=False
        if self.maintenance_layer_active or self.maintenance_layer_attempt:
            self._stop_maintenance_layer('关联的APL派发已暂停')
        self.priority_run.stop()
        self._reset_preemption_session()
        if kind=='priority' and isinstance(self.priority_config,tuple) and len(self.priority_config)>=3:
            self.priority_paused_config=(self.priority_config[0],self.priority_config[1],copy.deepcopy(self.priority_config[2]))
            self.priority_paused_reason=str(reason)
            # 原版 Runtime:Stop 在用户暂停时保留组游标和额度，但清空组消费标记。
            self.priority_group_consumed.clear()
            if self.priority_group_run is not None:
                pause=getattr(self.priority_group_run,'pause',None)
                if callable(pause): pause(reason)
            if self.priority_audit: self.priority_audit.write('priority_paused',reason=reason)
            self.priority_status.setText('优先级派发：已暂停；策略历史与匹配方案的技能组进度已保留')
        elif kind=='sequence' and isinstance(self.priority_config,tuple) and len(self.priority_config)>=4:
            self.sequence_paused_config=(self.priority_config[0],self.priority_config[1],
                copy.deepcopy(self.priority_config[2]),self.priority_config[3],self.sequence_config_mode)
            self.sequence_paused_reason=str(reason)
            self.sequence_run.pause(reason)
            if self.priority_audit: self.priority_audit.write('list_paused',reason=reason,index=self.sequence_run.index,
                step_successes=self.sequence_run.step_successes)
            self.sequence_status.setText('列表循环派发：已暂停；当前步骤、重复数、额度和技能组进度已保留')
        if self.maintenance_lease: self.maintenance_lease.close()
        self.sync_dispatch_toggle()
        return True

    def stop_priority(self,reason='手动停止',*,preserve_group=False,force=False):
        if preserve_group:
            return self.pause_priority(reason)
        # 实验口径：程序/记录/回执类问题只记录、不停止派发；用户主动停止仍照常生效。
        # 与 pause_priority 共用同一抑制判定，避免“stop 路径”绕过“问题不打断派发”的约定。
        if not force and self._problem_pause_suppressed(reason) and self._continue_after_dispatch_problem(reason):
            return False
        self._release_predispatch('停止时预派发按键未取得精确回执：'+str(reason))
        self.hud_single_shot=False
        was_active=self.priority_active or self.priority_run.phase in ('ARMED','LOCKED') or self.priority_run.attempted
        kind=self.dispatch_kind; self.priority_active=False
        self.maintenance_layer_pending_start=False
        if self.maintenance_layer_active or self.maintenance_layer_attempt:
            self._stop_maintenance_layer('关联的APL派发已停止')
        self.priority_run.stop()
        self._reset_preemption_session()
        unresolved=self.priority_run.attempted or self.maintenance_journal.exists()
        if self.priority_group_run is not None:
            if unresolved:
                pause=getattr(self.priority_group_run,'pause',None)
                if callable(pause): pause('停止时存在未决输入；组进度保留供人工核查')
            else:
                stop=getattr(self.priority_group_run,'stop',None)
                if callable(stop): stop(reason)
        if not unresolved:
            self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
        # 与原版 Runtime:Stop 一样，结束意图会取消技能组消费标记，但不伪装成 Reset。
        # 额度、触发记录和精确成功历史保留在内存中供诊断；新的 Start(true) 或显式重置再清理。
        self.priority_pending_trigger=None
        self.priority_group_consumed.clear(); self.priority_group_consumed_target=None
        self.priority_target_change_pending=None; self.priority_target_rebase_pending=False
        self.priority_paused_config=None; self.priority_paused_reason=None
        self.sequence_paused_config=None; self.sequence_paused_reason=None
        if kind=='sequence': self.sequence_run.stop(reason)
        if was_active and self.priority_audit:
            self.priority_audit.write('list_stopped' if kind=='sequence' else 'priority_stopped',reason=reason)
        if self.maintenance_lease: self.maintenance_lease.close()
        if kind=='sequence': self.sequence_status.setText('列表循环：运行意图已结束；本次历史保留，重新启动将重新初始化')
        else: self.priority_status.setText('优先级派发：运行意图已结束；本次历史保留，重新启动将重新初始化')
        self.sync_dispatch_toggle()
        return True

    def prepare_workspace_save(self):
        """保存前收住当前尝试；保留未变更运行身份的暂停快照。"""
        if not self.priority_active:
            return None
        kind=self.dispatch_kind
        identity=copy.deepcopy(self.priority_config)
        unresolved=self.priority_run.attempted or self.maintenance_journal.exists()
        self.pause_priority('保存工作区')
        if not unresolved and kind=='priority' and self.priority_group_run is not None:
            self.priority_group_run.prepare_plan_save()
            self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
        elif not unresolved and kind=='sequence':
            self.sequence_run.prepare_plan_save()
        self._save_runtime_snapshot=(kind,identity)
        return self._save_runtime_snapshot

    def finish_workspace_save(self,transition,saved):
        if not transition: return
        kind,identity=transition
        unchanged=(self.saved_run_configuration_matches('list' if kind=='sequence' else 'priority')
                   if saved else False)
        if not saved:
            reason='工作区未保存；运行保持暂停'
        elif unchanged:
            reason='工作区已保存；运行意图与运行配置保留为暂停状态，可手动继续'
        else:
            if kind=='sequence':
                self.sequence_paused_config=None
                self.sequence_paused_reason='保存后配置身份变化；再次启动将从新配置起点开始'
            else:
                self.priority_paused_config=None
                self.priority_paused_reason='保存后配置身份变化；再次启动将从新配置起点开始'
            reason='保存后活动方案或启用状态变化；旧运行历史不会套用到新配置'
        if kind=='sequence': self.sequence_status.setText('列表循环：'+reason)
        else: self.priority_status.setText('优先级派发：'+reason)
        self._save_runtime_snapshot=None
        self.sync_dispatch_toggle()
    def saved_run_configuration_matches(self,kind=None):
        """核对运行快照与已保存的活动方案；不依赖当前浏览选择或工作区草稿状态。"""
        expected=self.priority_config
        kind=kind or ('list' if self.dispatch_kind=='sequence' else 'priority')
        saved=self.workspace.saved
        if not isinstance(expected,tuple) or len(expected)<3 or not isinstance(saved,dict): return False
        class_token,scene,rows=expected[:3]
        if not isinstance(class_token,str) or not isinstance(scene,str) or not isinstance(rows,dict): return False
        source='manual' if kind=='list' else 'apl'
        selected=(saved.get('selectedPlans') or {}).get(source,'single')
        enabled=((saved.get('enabledPlans') or {}).get(source) or {})
        if selected!=scene or enabled.get(scene,scene=='single') is not True: return False
        if source=='apl':
            profiles=((saved.get('apl') or {}).get('custom') or {})
            saved_rows=(profiles.get(class_token) or {}).get(scene)
            return saved_rows==rows
        class_ref=expected[3] if len(expected)>3 and isinstance(expected[3],str) else None
        if self.sequence_config_mode is not None and self._read_loop_mode(saved)!=self.sequence_config_mode:
            return False
        profiles=saved.get('classProfiles') or {}
        if class_ref:
            return ((profiles.get(class_ref) or {}).get(scene))==rows
        matches=[profile.get(scene) for key,profile in profiles.items()
                 if isinstance(key,str) and key.split(':',1)[0]==class_token and isinstance(profile,dict)
                 and profile.get(scene)==rows]
        return len(matches)==1
    def _credit_group_step_on_dispatch(self,reason):
        """方案1（免回执推进）：输入已发送且接口接受即按派发次数计入技能组当前步骤。

        回执只作诊断留证，不决定步骤是否推进。每个已发送请求只会走「精确成功」
        与本路径之一，互斥，因此同一请求不会重复计数。组完成后按与精确成功相同
        的口径结算父策略与触发额度。返回 True 表示已推进或已完成结算。
        """
        group=self.priority_group_run
        if group is None: return False
        index=self.priority_group_step_index
        if not group.succeeded(index):
            # 身份不匹配也不整组回退（方案1：不因回执/匹配问题暂停派发）；留诊断。
            if self.priority_audit:
                self.priority_audit.write('priority_group_step_credit_skipped',
                    reason=str(reason),step_index=index,group_index=self.priority_group_index,
                    group_reason=group.reason,input_outcome=getattr(self.priority_run,'input_outcome',None))
            self.priority_group_step_index=None
            return False
        if self.priority_audit:
            self.priority_audit.write('priority_group_step_credited_on_dispatch',
                step_index=index,group_index=self.priority_group_index,reason=str(reason),
                phase=group.phase,note='接口已接受；按派发次数计入步骤，回执仅留证')
        group_finished=False; group_completed=False
        if group.phase=='COMPLETED':
            terminal=group.last_group_terminal
            group_finished=(isinstance(terminal,dict) and terminal.get('finished') is True
                and terminal.get('parent_index')==1)
            group_completed=(group_finished and terminal.get('completed') is True)
            if group_finished and type(self.priority_group_index) is int:
                self.priority_group_consumed.add(self.priority_group_index)
                pending=self.priority_pending_trigger
                if (group_completed and isinstance(pending,dict)
                        and pending.get('group') is True and pending.get('index')==self.priority_group_index):
                    if not self.priority_trigger_policy.succeeded(pending.get('key'),pending.get('trigger'),
                            epoch=pending.get('epoch'),target=pending.get('target')):
                        if self.priority_audit:
                            self.priority_audit.write('priority_trigger_state_error',
                                index=pending.get('index'),source='group_credit_on_dispatch')
                    self.priority_pending_trigger=None
        if group_finished:
            if self.priority_audit:
                self.priority_audit.write('priority_group_completed',group_index=self.priority_group_index,
                    successful_groups=group.completed_groups,source='credit_on_dispatch')
            self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
            if isinstance(self.priority_pending_trigger,dict) and self.priority_pending_trigger.get('group') is True:
                self.priority_pending_trigger=None
        else:
            # 组内部 step_index 已前进；清游标让下一帧 prepare 选下一步。
            self.priority_group_step_index=None
        return True
    def retry_unconfirmed_dispatch(self,reason,event_sequence=None,*,allow_review=False):
        kind='list' if self.dispatch_kind=='sequence' else 'priority'
        if self.settle_rejected_interface(self.priority_run,self.priority_audit,self.priority_request_id,kind):
            self.priority_input_sent=False;self.priority_receipt=ReceiptMatcher()
            self.priority_request_id=uuid.uuid4().hex;self.priority_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
            label=self.sequence_status if kind=='list' else self.priority_status
            label.setText('配置阻断：接口明确未调用原生发送；问题已收集，不推进步骤，不消耗系统失败预算')
            self.sync_dispatch_toggle();return True
        if allow_review and self.defer_accepted_attempt(self.priority_run,self.priority_audit,self.priority_request_id,kind,reason):
            self.priority_input_sent=False;self.priority_receipt=ReceiptMatcher()
            if self.priority_group_run is not None:
                # 方案1（免回执推进）：该请求已确认「输入已发送且接口接受」，
                # 按派发次数计入当前步骤，不因回执未知整组回退。回执只作诊断留证。
                self._credit_group_step_on_dispatch(reason)
            self.priority_run=SingleAttempt();self.priority_pending_trigger=None
            self.priority_request_id=uuid.uuid4().hex;self.priority_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
            self.priority_receipt_epoch=None;self.priority_receipt_state=None
            if kind=='priority' and self.priority_config:self.priority_run.arm_priority(self.priority_config[2],self.priority_config[0])
            label=self.sequence_status if kind=='list' else self.priority_status
            label.setText('回执未知已独立留证；本步按派发次数计入，运行意图保持，其他APL条目继续')
            self.sync_dispatch_toggle();return True
        if not self.priority_run.external_call_started and self.maintenance_journal.exists():
            if self.priority_audit:
                self.priority_audit.write(kind+'_attempt_not_sent_record_locked',
                    request_id=self.priority_request_id,spellID=self.priority_run.attempted_spell_id,
                    reason=str(reason),input_outcome='NOT_CALLED',input_call_started=False,
                    note='当前调用栈确认输入器未调用，但旧持久记录无法安全结清；停止并保留锁')
            self.pause_priority('输入器未调用，但尝试记录无法安全结清')
            status='已确认输入器未调用；持久记录无法安全结清，已停止并保留锁'
            if kind=='list': self.sequence_status.setText('列表循环：'+status)
            else: self.priority_status.setText('优先级派发：'+status)
            self.priority_input_sent=False; self.priority_retry_at=None
            if self.maintenance_lease: self.maintenance_lease.close()
            self.sync_dispatch_toggle(); return False
        if not self.priority_run.external_call_started and not self.maintenance_journal.exists():
            if not self.priority_audit or not self.priority_audit.write(kind+'_attempt_not_sent',
                    request_id=self.priority_request_id,spellID=self.priority_run.attempted_spell_id,
                    row_index=self.priority_run.attempted_row_index,reason=str(reason),
                    event_sequence=event_sequence,input_outcome=self.priority_run.input_outcome,
                    input_call_started=False,
                    note='当前调用栈确认输入器尚未调用；可安全重新评估'):
                self.stop_priority('未调用尝试审计记录失败')
                status='已确认输入器未调用，但审计记录失败；派发已停止'
                if kind=='list': self.sequence_status.setText('列表循环：'+status)
                else: self.priority_status.setText('优先级派发：'+status)
                return False
            if not self.priority_run.rearm_if_input_not_called():
                self.stop_priority('无法安全重建未发送尝试'); return False
            self.priority_input_sent=False; self.priority_receipt=ReceiptMatcher()
            self.priority_request_id=uuid.uuid4().hex; self.priority_receipt_epoch=None
            self.priority_receipt_state=None; self.priority_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
            status='确认输入函数未调用；重新评估当前候选'
            if kind=='list': self.sequence_status.setText('列表循环：'+status)
            else: self.priority_status.setText('优先级派发：'+status)
            return True
        if self.priority_audit:
            self.priority_audit.write(kind+'_attempt_unconfirmed',request_id=self.priority_request_id,
                spellID=self.priority_run.attempted_spell_id,row_index=self.priority_run.attempted_row_index,
                reason=str(reason),event_sequence=event_sequence,
                input_outcome=self.priority_run.input_outcome,
                input_call_started=self.priority_run.external_call_started,
                **self.priority_receipt.diagnostic_fields(),
                note='回执未知独立留证：不认定成功、不锁游标、不要求人工核查；下一帧按公开状态重评')
        # 实验口径（全部自动继续）：回执未知/无法归因属于“问题”，只记录、不暂停。
        # 列表与技能组的游标不锁死——技能若已生效，效果会在冷却/施法/资源等公开状态里
        # 体现，下一帧按实时条件重新评估自然推进；未生效则重试，无需用户核查或解除锁定。
        # 走统一的“问题后继续”机制，不覆盖它设定的重试时间。
        continue_reason='回执未确认：'+str(reason)
        if self._problem_pause_suppressed(continue_reason):
            self._continue_after_dispatch_problem(continue_reason)
            return True
        status='回执未确认（'+str(reason)+'）；已暂停且不重发，运行进度保留'
        self.pause_priority('输入结果未知；待人工核查')
        # 停止新的输入，但保留 PENDING 匹配器的只读监听资格。
        self.priority_input_sent=(self.priority_receipt.state=='PENDING')
        self.priority_retry_at=None
        if self.dispatch_kind=='sequence': self.sequence_run.pause('输入结果未知；不自动重发')
        if kind=='list': self.sequence_status.setText('列表循环：'+status)
        else: self.priority_status.setText('优先级派发：'+status)
        if self.maintenance_lease: self.maintenance_lease.close()
        self.sync_dispatch_toggle()
        return False
    def _no_start_retry_block(self,fields,event_sequence):
        kind='list' if self.dispatch_kind=='sequence' else 'priority'
        pending=self.priority_receipt.pending
        if kind not in ('list','priority') or not self.priority_active:
            return '运行意图已结束'
        if not self.priority_input_sent or not self.priority_run.external_call_started:
            return '没有确认输入调用已发生'
        if self.priority_receipt.state!='PENDING' or pending is None:
            return '施法回执状态不允许安全重评'
        if getattr(self.priority_receipt,'foreign_cast_observed',False):
            return '观察到其他技能施法，但本次尝试缺少可关联终态；不能证明没有起手'
        if self.priority_receipt.cast_token is not None:
            return '已观察到施法起手但没有精确终态；结果未知，不能自动重评'
        if not isinstance(fields,dict): return '当前观察帧缺失'
        frame=fields.get('采集帧身份')
        if not isinstance(frame,dict): return '当前 AP 帧身份未知'
        session=frame.get('session'); stamp=frame.get('observed_at'); now=time.monotonic()
        if type(session) is not int or session!=pending.session: return 'AP 会话与本次请求不一致'
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5:
            return 'WAIT：当前 AP 帧过期，等待新鲜状态'
        if fields.get('施法')!=0: return 'WAIT：游戏仍报告施法中或施法状态未知'
        event_state=fields.get('施法事件观察')
        if not isinstance(event_state,dict) or event_state.get('身份版本')!=2:
            return '公开施法事件身份不可用'
        latest_sequence=event_state.get('序号')
        if (type(latest_sequence) is not int or latest_sequence!=event_sequence
                or latest_sequence!=pending.event_baseline
                or latest_sequence!=self.priority_receipt.last_sequence):
            return '请求发出后施法事件序号变化，无法证明没有起手'
        events=event_state.get('事件')
        if not isinstance(events,(list,tuple)) or any(
                not isinstance(event,dict) or type(event.get('序号',event.get('sequence'))) is not int
                or event.get('序号',event.get('sequence'))>pending.event_baseline for event in events):
            return '施法事件记录与公开序号不一致'
        epoch=self.protection.guard.epoch() if self.protection and self.protection.guard else None
        if type(epoch) is not int or epoch!=self.priority_receipt_epoch:
            return '人工输入代次变化，保留待核查锁'
        if self.maintenance_journal.state() not in ('INPUT_CALLING','INPUT_UNKNOWN'):
            return '持久尝试记录未处于可能已调用输入阶段'
        if not self.saved_run_configuration_matches(kind):
            return '已保存的运行方案已变化'
        actions=fields.get('动作目录')
        matches=[a for a in actions if isinstance(a,dict) and a.get('kind')=='spell'
                 and a.get('id')==pending.spell_id] if isinstance(actions,list) else []
        if len(matches)!=1: return 'WAIT：当前技能按键身份暂不可确认'
        from binding_codes import binding_from_token
        binding=binding_from_token(matches[0].get('key'))
        if not binding: return 'WAIT：当前技能按键身份暂不可确认'
        if not self.protection: return 'WAIT：输入保护尚未就绪'
        permit,reason=self.protection.preflight(binding)
        if permit is None: return 'WAIT：输入保护暂不放行：'+str(reason)
        return None
    def retry_after_no_start_timeout(self,fields,event_sequence):
        kind='list' if self.dispatch_kind=='sequence' else 'priority'
        attempt=self.priority_receipt.pending
        if attempt is None: return False
        if self.priority_receipt.state!='PENDING' or self.priority_receipt.cast_token is not None:
            return False
        now=time.monotonic()
        receipt={'status':'NO_START_TIMEOUT','sequence':event_sequence,'spellID':attempt.spell_id,
                 'castToken':None,'kind':None,'basis':'NO_START_TIMEOUT_AFTER_750MS'}
        if kind=='priority':
            replacement=SingleAttempt()
            if not self.priority_config or not replacement.arm_priority(self.priority_config[2],self.priority_config[0]):
                return False
        else:
            # 列表循环或技能组由其原状态机在下一次采样中重建当前候选；不推进步骤。
            replacement=SingleAttempt()
        elapsed_ms=max(0,int((now-attempt.issued_at)*1000))
        audit_event=kind+'_attempt_no_start_timeout'
        audit_fields={'request_id':attempt.request_id,'spellID':attempt.spell_id,'row_index':self.priority_row_index,
            'group_index':self.priority_group_index,'group_step_index':self.priority_group_step_index,
            'event_sequence':event_sequence,'elapsed_ms':elapsed_ms,
            'retry_delay_seconds':DISPATCH_FAILURE_RETRY_SECONDS}
        audit_fields.update({'basis':receipt['basis'],
            'note':'公开施法状态为空闲、起手事件序号未变化、人工输入代次未变化，且持久记录处于已调用阶段；按可证明未起手处理并重评'})
        if not self.priority_audit or not self.priority_audit.write(audit_event,**audit_fields):
            self.retry_unconfirmed_dispatch('无起手超时审计记录写入失败',event_sequence)
            return False
        if not self.maintenance_journal.resolve(attempt.request_id,'NO_START_TIMEOUT',receipt):
            self.priority_active=False; self.priority_input_sent=False
            self.priority_status.setText('派发已锁定：无起手超时已记录，但持久尝试无法结清；需人工核查')
            if kind=='list': self.sequence_status.setText('列表循环已锁定：持久尝试无法结清；需人工核查')
            if self.maintenance_lease: self.maintenance_lease.close()
            self.sync_dispatch_toggle(); return False
        self.issue_collector.mark_resolved(attempt.request_id)
        self.priority_input_sent=False; self.priority_run=replacement
        self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
        self.priority_receipt_epoch=None; self.priority_receipt_state=None; self.priority_row_index=None
        self.priority_retry_at=now+DISPATCH_FAILURE_RETRY_SECONDS
        if self.priority_audit.write(kind+'_attempt_retry_scheduled',request_id=self.priority_request_id,
                previous_request_id=attempt.request_id,spellID=attempt.spell_id,
                retry_delay_seconds=DISPATCH_FAILURE_RETRY_SECONDS,
                reevaluation='priority_top' if kind=='priority' and self.priority_group_run is None else 'current_step') is not True:
            self.priority_active=False
            self.priority_status.setText('派发已停止：重试已结清但审计日志写入失败')
            if kind=='list': self.sequence_status.setText('列表循环已停止：重试已结清但审计日志写入失败')
            if self.maintenance_lease: self.maintenance_lease.close()
            self.sync_dispatch_toggle(); return False
        status=('750 毫秒内没有施法起手，且事件、输入代次及持久记录均确认未起手；再等待至少 150 毫秒，并在下一次工作台轮询从优先级首项重新评估'
                if kind=='priority' and self.priority_group_run is None else
                '750 毫秒内没有施法起手，且相关身份均确认未变化；再等待至少 150 毫秒，并在下一次工作台轮询重试当前步骤')
        if kind=='list': self.sequence_status.setText('列表循环：'+status)
        else: self.priority_status.setText('优先级派发：'+status)
        return True
    def wait_or_retry_unconfirmed_dispatch(self,event_sequence=None,fields=None):
        # 已暂停的未决尝试只监听晚到终态，不再次触发超时、重试或输入。
        if not self.priority_active: return
        now=time.monotonic(); attempt=self.priority_receipt.pending
        if fields is None: fields=self.latest_fields
        if self.priority_receipt.state=='AMBIGUOUS':
            self.retry_unconfirmed_dispatch('施法回执无法关联：'+str(self.priority_receipt.failure_code)+'；'+self.priority_receipt.reason+'；保留待核查记录',event_sequence,allow_review=True)
            return
        if isinstance(fields,dict) and fields.get('施法')!=0:
            status='游戏仍报告施法中或施法状态未知；等待当前施法结束'
            if self.dispatch_kind=='sequence': self.sequence_status.setText('列表循环：'+status)
            else: self.priority_status.setText('优先级派发：'+status)
            return
        elapsed=(now-attempt.issued_at) if attempt is not None else 0.0
        if elapsed>=DISPATCH_NO_START_TIMEOUT_SECONDS:
            block=self._no_start_retry_block(fields,event_sequence)
            if block is None:
                handled=self.retry_after_no_start_timeout(fields,event_sequence)
                if handled or not self.priority_active: return
            elif block.startswith('WAIT：'):
                status='暂缓重评；'+block[5:]
                if self.dispatch_kind=='sequence': self.sequence_status.setText('列表循环：'+status)
                else: self.priority_status.setText('优先级派发：'+status)
                return
            reason='750 毫秒未观察到起手，但不能安全确认无起手：'+(block or '重试准备失败')
            self.retry_unconfirmed_dispatch(reason,event_sequence,allow_review=True)
        else:
            status='已发送；等待公开施法起手或成功／失败回执'
            if self.dispatch_kind=='sequence': self.sequence_status.setText('列表循环：'+status)
            else: self.priority_status.setText('优先级派发：'+status)
    def stop_maintenance(self,reason='手动或配置操作停止'):
        was_armed=self.maintenance_active; self.maintenance_active=False; self.maintenance_run.stop()
        if was_armed and self.maintenance_audit: self.maintenance_audit.write('maintenance_stopped',reason=reason)
        if self.maintenance_lease: self.maintenance_lease.close()
        self.maintenance_status.setText('增益维护：'+self.maintenance_run.reason)
        self.sync_dispatch_toggle()
    def clear_maintenance_lock(self):
        if self.priority_active or self.maintenance_active or self.maintenance_layer_active or self.maintenance_run.phase=='ARMED' or self.priority_run.phase=='ARMED': self.statusBar().showMessage('请先停止当前输入任务',8000); return
        pending=self.maintenance_journal.exists()
        error_locked=bool(self.protection and getattr(self.protection,'error_locked',False))
        if not pending and not error_locked: self.statusBar().showMessage('没有需要人工核查的输入记录',8000); return
        if self.protection and self.protection.dispatcher.recovery_pending(): self.statusBar().showMessage('存在待恢复按键，不能解除',8000); return
        if self.maintenance_lease is None: self.maintenance_lease=MaintenanceLease()
        if not self.maintenance_lease.acquire(): self.maintenance_status.setText('另一 Tactic Echo Console 实例正在运行'); return
        journal_snapshot=self.maintenance_journal.snapshot() if pending else {'state':'CLEAR'}
        stage=journal_snapshot.get('state')
        outcome=journal_snapshot.get('input_outcome')
        outcome_detail={
            'INTERFACE_ACCEPTED_GAME_PENDING':'Windows 输入接口已接受序列，但游戏结果尚未由公开回执确认',
            'INTERFACE_PARTIAL_RESULT_UNKNOWN':'输入接口报告部分输入，游戏结果未知',
            'INTERFACE_EXCEPTION_RESULT_UNKNOWN':'输入接口发生异常，游戏结果未知',
            'INTERFACE_REJECTED_BEFORE_NATIVE_CALL':'接口在原生发送前拒绝，保留核查记录',
            'INTERFACE_REPORTED_FAILURE_RESULT_UNKNOWN':'输入接口报告失败，游戏结果未知',
        }.get(outcome,'输入调用阶段或结果未知')
        detail=('连续输入异常达到保护阈值' if error_locked else
                outcome_detail if stage=='INPUT_UNKNOWN' else
                '输入器可能已调用；精确结果待核查' if stage=='INPUT_CALLING' else
                '尝试记录不可读取')
        answer=QMessageBox.question(self,'核查待处理尝试',f'{detail}。请检查游戏状态、运行日志，并确认相关按键已经释放。手动解除不会证明旧施法成功。确定解除锁定吗？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:
            if not self.maintenance_run.attempted: self.maintenance_lease.close()
            return
        if self.maintenance_audit is None: self.maintenance_audit=self._session_log(self.root/'maintenance-audit')
        if not self.maintenance_audit.write('maintenance_manual_unlock',note='用户确认已核查；不推断旧请求成功'):
            self.maintenance_status.setText('审计日志不可写，不能解除锁定'); return
        if pending and not self.maintenance_journal.clear(): self.maintenance_status.setText('锁定记录无法清除'); return
        if error_locked:
            ok,reason=self.protection.recover_dispatch_error()
            if not ok: self.maintenance_status.setText('输入异常状态恢复失败：'+reason); return
        self.maintenance_run=SingleAttempt(); self.maintenance_active=False; self.maintenance_receipt=ReceiptMatcher(); self.maintenance_request_id=None
        self.maintenance_receipt_epoch=None; self.maintenance_receipt_state=None; self.maintenance_input_sent=False; self.maintenance_retry_at=None
        self.priority_run=SingleAttempt(); self.priority_active=False
        if self.dispatch_kind=='sequence': self.sequence_run.pause('旧锁已由用户核查解除；等待显式继续')
        if self.dispatch_kind=='priority' and self.priority_config and self.priority_paused_config:
            self.priority_paused_reason='旧锁已由用户核查解除；等待显式继续'
        elif self.dispatch_kind=='sequence' and self.sequence_paused_config:
            self.sequence_paused_reason='旧锁已由用户核查解除；等待显式继续'
        self.priority_input_sent=False; self.priority_retry_at=None; self.maintenance_lease.close()
        self.maintenance_status.setText('旧尝试已由用户手动核查并解除；未推断成功')
        self.sync_dispatch_toggle()
    def toggle_observation(self):
        if self.observer is None:
            self.statusBar().showMessage('观察服务不可用',5000); return
        if self.observer.thread and self.observer.thread.is_alive() and not self.observer.stop_event.is_set(): self.stop_observation()
        else: self.start_observation()
    def start_observation(self):
        if self.observer is None: return
        self.observer.start(); self.observation_status='CONNECTING'; self.observation_reason='等待 Format 10 观察'
        self.observe_action.setText('停止公开状态观察'); self._set_state_text('等待观察'); self.sync_hud()
    def stop_observation(self):
        if self.observer is None: return
        self.stop_maintenance('AP 观察停止')
        self.pause_priority('AP 观察停止')
        if self.protection and self.protection.started: self.protection.observe_frame(None,None,False)
        self.observer.stop()
        self.latest_fields=None
        previous_live=self.current_class
        if previous_live: self.historical_class=previous_live
        self.current_class=None
        while not self.observer.events.empty():
            try: self.observer.events.get_nowait()
            except queue.Empty: break
        self.observe_action.setText('启动公开状态观察'); self._set_state_text('观察已停止'+self._identity_summary())
        self.observation_status='DISCONNECTED'; self.observation_reason='观察已停止'; self.sync_hud()
        if self.browse=='自动' and previous_live: self.refresh_plans(preserve=False)
        self.update_strategy_preview()
    def set_maintenance_priority_enabled(self,enabled):
        enabled=bool(enabled)
        self.app_settings['maintenance_priority_over_apl']=enabled
        try: self.app_settings_store.save(self.app_settings)
        except Exception as exc: self.statusBar().showMessage('保存增益优先设置失败：'+str(exc),6000)
        if enabled:
            if self.priority_active and isinstance(self.priority_config,tuple):
                if self.maintenance_journal.exists():
                    self.maintenance_layer_pending_start=True
                    self.maintenance_status.setText('增益维护优先：等待当前APL输入回执结清后启用')
                    self.app_settings['maintenance_priority_over_apl']=True
                else:
                    self.maintenance_layer_pending_start=False
                    self._try_start_maintenance_layer(self.priority_config[0])
        elif self.maintenance_layer_active or self.maintenance_layer_attempt or self.maintenance_layer_pending_start:
            self.maintenance_layer_pending_start=False
            self._stop_maintenance_layer('用户关闭增益优先于APL')
            if self.maintenance_layer_attempt:
                self.maintenance_status.setText('增益维护优先：已关闭；等待当前增益尝试结清后恢复纯APL')
        self.sync_dispatch_toggle()

    def _maintenance_priority_requested(self):
        return self.app_settings.get('maintenance_priority_over_apl',False) is True

    def _maintenance_priority_configured(self,class_token):
        if not self._maintenance_priority_requested() or not isinstance(class_token,str): return False
        try:
            saved=self.workspace.saved
            if self.workspace.dirty or not isinstance(saved,dict): return False
            config=(saved.get('maintenance') or {}).get(class_token)
            current=((self.workspace.data or {}).get('maintenance') or {}).get(class_token) if isinstance(self.workspace.data,dict) else None
            if config!=current: return False
            configured_maintenance(config)
            return True
        except (ValueError,TypeError): return False

    def _try_start_maintenance_layer(self,class_token):
        self.maintenance_layer_active=False; self.maintenance_layer_blocking=False
        if not self._maintenance_priority_requested() or self.hud_single_shot: return False
        if self.maintenance_active or self.maintenance_layer_attempt or self.maintenance_journal.exists():
            self.maintenance_status.setText('增益维护优先未启用：已有增益维护或待核查输入')
            return False
        try:
            if self.workspace.error or self.workspace.dirty or not isinstance(self.workspace.saved,dict):
                raise ValueError('工作区草稿未保存')
            saved=(self.workspace.saved.get('maintenance') or {}).get(class_token)
            current=((self.workspace.data or {}).get('maintenance') or {}).get(class_token) if isinstance(self.workspace.data,dict) else None
            if saved!=current: raise ValueError('增益草稿与已保存配置不一致')
            configured=configured_maintenance(saved)
            run=SingleAttempt()
            if not run.arm(configured,class_token): raise ValueError(run.reason)
            audit=self._session_log(self.root/'maintenance-audit')
            if not audit.write('maintenance_priority_armed',class_token=class_token,mode='priority_over_apl',rows=len(configured['rows'])):
                raise ValueError('增益维护审计日志不可写')
        except (ValueError,TypeError,RuntimeError) as exc:
            self.maintenance_status.setText('增益维护优先未启用：'+str(exc))
            return False
        self.maintenance_run=run; self.maintenance_config=copy.deepcopy(saved); self.maintenance_audit=audit
        self.maintenance_layer_pending_start=False
        self.maintenance_receipt=ReceiptMatcher(); self.maintenance_request_id=uuid.uuid4().hex
        self.maintenance_receipt_epoch=None; self.maintenance_receipt_state=None
        self.maintenance_input_sent=False; self.maintenance_retry_at=None; self.maintenance_last_block=None
        self.maintenance_layer_active=True; self.maintenance_layer_attempt=False; self.maintenance_layer_blocking=False
        self.maintenance_status.setText('增益维护：已随APL启用全局优先；每次派发前先检查增益')
        return True

    def _stop_maintenance_layer(self,reason):
        was=self.maintenance_layer_active
        self.maintenance_layer_active=False
        if not self.maintenance_layer_attempt:
            self.maintenance_layer_blocking=False
            self.maintenance_run.stop()
        if was:
            if self.maintenance_audit:
                try: self.maintenance_audit.write('maintenance_priority_stopped',reason=str(reason))
                except Exception: pass
            if not self.maintenance_layer_attempt:
                self.maintenance_status.setText('增益维护优先：已停止（'+str(reason)+'）')

    def _halt_maintenance_layer(self,reason):
        self.maintenance_layer_active=False; self.maintenance_layer_blocking=False
        if self.maintenance_audit:
            try: self.maintenance_audit.write('maintenance_priority_halted',reason=str(reason))
            except Exception: pass
        self.maintenance_status.setText('增益维护优先已停止：'+str(reason))
        stop_apl=bool(self.priority_active or self.priority_run.phase in ('ARMED','LOCKED') or self.priority_run.attempted)
        self.maintenance_layer_attempt=False
        if stop_apl:
            self.stop_priority(str(reason),force=True)
        self.sync_dispatch_toggle()

    def _maintenance_layer_blocks_apl(self):
        if not self.priority_active: return False
        if self.maintenance_layer_blocking: return True
        if self.maintenance_layer_active or self.maintenance_layer_attempt:
            if self.maintenance_run.phase=='LOCKED' or self.maintenance_input_sent:
                return True
        return False

    def _apl_idle_for_maintenance_preemption(self):
        if not self.priority_active or not isinstance(self.priority_config,tuple): return False
        if self.priority_run.phase=='LOCKED' or self.priority_run.attempted or self.priority_input_sent:
            return False
        if self.predispatch is not None or self.priority_tail_intent is not None or self.priority_tail_handoff is not None:
            return False
        if self.priority_preempt_followup is not None: return False
        return True

    def tick_maintenance(self,fields,actions):
        if (self.maintenance_layer_pending_start and not self.maintenance_layer_active
                and self.priority_active and isinstance(self.priority_config,tuple)
                and not self.maintenance_journal.exists()
                and self._apl_idle_for_maintenance_preemption()):
            self.maintenance_layer_pending_start=False
            self._try_start_maintenance_layer(self.priority_config[0])
        layer_owned=bool(self.maintenance_layer_active or self.maintenance_layer_attempt)
        if self.maintenance_layer_active:
            self.maintenance_layer_blocking=False
            if not self.priority_active:
                self._stop_maintenance_layer('关联的APL派发未运行')
                layer_owned=bool(self.maintenance_layer_attempt)
        token=self.maintenance_run.class_token
        running=bool(self.maintenance_active or self.maintenance_layer_active or self.maintenance_layer_attempt)
        if running and (not token or self.current_class!=token):
            if layer_owned:
                if self.maintenance_layer_attempt and self.maintenance_run.phase=='LOCKED' and self.maintenance_input_sent:
                    self.maintenance_layer_active=False; self.maintenance_layer_blocking=False
                    if self.priority_active: self.stop_priority('已确认的实时职业变化',force=True)
                else:
                    self._stop_maintenance_layer('实时职业身份变化或未知')
                    self.maintenance_layer_attempt=False
                    if self.priority_active: self.stop_priority('已确认的实时职业变化')
                    return
            else:
                self.stop_maintenance('实时职业身份变化或未知'); return
        layer_owned=bool(self.maintenance_layer_active or self.maintenance_layer_attempt)
        if self.maintenance_run.phase=='LOCKED' and self.maintenance_input_sent and getattr(self.maintenance_run,'attempted_action_kind',None)=='item':
            reason='物品使用无公开施法回执；接口已接受，游戏结果保持未知并独立留证，不推定为成功'
            if self.defer_accepted_attempt(self.maintenance_run,self.maintenance_audit,self.maintenance_request_id,'maintenance',reason):
                self.maintenance_input_sent=False; self.maintenance_receipt=ReceiptMatcher()
                self.maintenance_run=SingleAttempt()
                if layer_owned:
                    self.maintenance_layer_attempt=False
                    if self.maintenance_layer_active and self.maintenance_run.arm(configured_maintenance(self.maintenance_config),token):
                        self.maintenance_request_id=uuid.uuid4().hex; self.maintenance_receipt_epoch=None
                        self.maintenance_receipt_state=None; self.maintenance_retry_at=time.monotonic()+0.75
                        self.maintenance_last_block=None
                        self.maintenance_status.setText('增益维护优先：物品输入已发送；无公开施法回执，已按未知留证并等待 750 毫秒后按实时状态重新评估；期间继续APL')
                    elif self.maintenance_layer_active:
                        self._stop_maintenance_layer('无法建立下一轮评估')
                        self.maintenance_status.setText('增益维护优先已停止：无法建立下一轮评估')
                    else:
                        self.maintenance_status.setText('增益维护优先：物品输入已按未知留证；优先层已停止')
                else:
                    if self.maintenance_run.arm(configured_maintenance(self.maintenance_config),token):
                        self.maintenance_request_id=uuid.uuid4().hex; self.maintenance_receipt_epoch=None
                        self.maintenance_receipt_state=None; self.maintenance_retry_at=time.monotonic()+0.75
                        self.maintenance_last_block=None
                        self.maintenance_status.setText('增益维护：物品输入已发送；无公开施法回执，已按未知留证并等待 750 毫秒后按实时状态重新评估')
                    else:
                        self.maintenance_active=False
                        self.maintenance_status.setText('增益维护已停止：无法建立下一轮评估')
                self.sync_dispatch_toggle(); return
            if layer_owned:
                self.maintenance_input_sent=False; self.maintenance_layer_attempt=False
                self._halt_maintenance_layer('物品输入结果无法安全留证；持久锁保留')
            else:
                self.maintenance_active=False; self.maintenance_input_sent=False
                self.maintenance_status.setText('增益维护已锁定：物品输入结果无法安全留证；持久锁保留')
                self.sync_dispatch_toggle()
            return
        if self.maintenance_run.phase=='LOCKED' and self.maintenance_input_sent:
            event_state=fields.get('施法事件观察') if isinstance(fields,dict) else None
            frame=fields.get('采集帧身份') if isinstance(fields,dict) else None
            epoch=(self.protection.guard.epoch() if self.protection and self.protection.guard else None)
            manual_clear=type(epoch) is int and epoch==self.maintenance_receipt_epoch
            identity=frame.get('session') if isinstance(frame,dict) else None
            if isinstance(event_state,dict) and type(identity) is int:
                matches=self.maintenance_receipt.observe(identity,event_state.get('事件',()),True,(manual_clear if self.app_settings.get('diagnostic_manual_receipt_guard',False) else True),
                    event_state.get('身份版本'),event_state.get('序号'),
                    unstarted_terminal_allowed=manual_clear,observed_at=time.monotonic())
                new_state=(self.maintenance_receipt.state,self.maintenance_receipt.reason)
                if new_state!=self.maintenance_receipt_state:
                    if not persist_receipt_state(self.maintenance_audit,'maintenance_receipt_state',
                            request_id=self.maintenance_request_id,state=new_state[0],reason=new_state[1],
                            event_sequence=event_state.get('序号'),matches=matches,manual_input_unchanged=manual_clear,
                            **self.maintenance_receipt.diagnostic_fields()):
                        if layer_owned:
                            self.maintenance_layer_attempt=False
                            self._halt_maintenance_layer('回执状态日志不可写；未决锁保留')
                        else:
                            self.maintenance_active=False
                            self.maintenance_status.setText('增益维护已锁定：回执状态日志不可写；未决锁保留')
                            self.sync_dispatch_toggle()
                        return
                    self.maintenance_receipt_state=new_state
                if matches:
                    observed=matches[-1]
                    terminal='SUCCEEDED' if observed['status']=='OBSERVED_SUCCEEDED' else 'FAILED'
                    if not persist_receipt_resolution(self.maintenance_journal,self.maintenance_audit,
                            self.maintenance_request_id,terminal,observed,'maintenance_attempt_resolved'):
                        if layer_owned:
                            self.maintenance_layer_attempt=False
                            self._halt_maintenance_layer('终态日志或持久尝试结清失败；需人工核查')
                        else:
                            self.maintenance_active=False
                            self.maintenance_status.setText('增益维护已锁定：终态日志或持久尝试结清失败；需人工核查')
                            self.sync_dispatch_toggle()
                        return
                    self.issue_collector.mark_resolved(self.maintenance_request_id)
                    if terminal=='SUCCEEDED':
                        self.cast_history.mark_strategy_success(token,observed.get('spellID'))
                    self.maintenance_input_sent=False; self.maintenance_receipt=ReceiptMatcher()
                    current=(self.workspace.data.get('maintenance') or {}).get(token) if isinstance(self.workspace.data,dict) else None
                    if layer_owned:
                        can_continue=(self.maintenance_layer_active and self.priority_active and current==self.maintenance_config
                                      and not self.workspace.dirty and self.current_class==token
                                      and self.protection and self.protection.started)
                    else:
                        can_continue=(self.maintenance_active and current==self.maintenance_config and not self.workspace.dirty
                                      and self.current_class==token and self.protection and self.protection.started)
                    if can_continue:
                        self.maintenance_run=SingleAttempt()
                        if self.maintenance_run.arm(configured_maintenance(self.maintenance_config),token):
                            self.maintenance_request_id=uuid.uuid4().hex; self.maintenance_receipt_epoch=None
                            self.maintenance_receipt_state=None; self.maintenance_retry_at=time.monotonic()+0.75
                            self.maintenance_last_block=None
                            if layer_owned:
                                self.maintenance_layer_attempt=False
                                self.maintenance_status.setText('增益维护优先：已由'+_receipt_basis_text(observed)+'核实'+('成功' if terminal=='SUCCEEDED' else '失败')+
                                    '；至少等待 750 毫秒后按实时状态重新评估增益，期间继续APL')
                            else:
                                self.maintenance_status.setText('增益维护：已由'+_receipt_basis_text(observed)+'核实'+('成功' if terminal=='SUCCEEDED' else '失败')+
                                    '；至少等待 750 毫秒，并在下一次工作台轮询后重新评估当前列表和光环／CDM状态')
                        else:
                            if layer_owned:
                                self.maintenance_layer_attempt=False; self._stop_maintenance_layer('无法建立下一轮评估')
                                self.maintenance_status.setText('增益维护优先已停止：无法建立下一轮评估')
                            else:
                                self.maintenance_active=False
                                self.maintenance_status.setText('增益维护已停止：无法建立下一轮评估')
                    else:
                        if layer_owned:
                            self.maintenance_layer_attempt=False
                            if self.maintenance_layer_active:
                                self._stop_maintenance_layer('增益配置或运行前提变化')
                            self.maintenance_status.setText('增益维护优先：上次增益尝试已结清；优先层已停止')
                        else:
                            self.maintenance_active=False; self.maintenance_run=SingleAttempt()
                            self.maintenance_config=None; self.maintenance_retry_at=None
                            if self.maintenance_lease: self.maintenance_lease.close()
                            self.maintenance_status.setText('增益维护：本次施法回执已核实；持续意图已停止')
                    self.sync_dispatch_toggle(); return
                if self.maintenance_receipt.state=='PENDING':
                    self.maintenance_status.setText(('增益维护优先：已发送；等待匹配的施法回执或唯一同技能公开失败终态' if layer_owned else
                        '增益维护：已发送；等待匹配的施法回执或唯一同技能公开失败终态'))
                    self.sync_dispatch_toggle(); return
                if self.defer_accepted_attempt(self.maintenance_run,self.maintenance_audit,self.maintenance_request_id,'maintenance',self.maintenance_receipt.reason):
                    self.maintenance_input_sent=False;self.maintenance_receipt=ReceiptMatcher();self.maintenance_run=SingleAttempt()
                    if layer_owned:
                        self.maintenance_layer_attempt=False
                        if self.maintenance_layer_active and self.maintenance_run.arm(configured_maintenance(self.maintenance_config),token):
                            self.maintenance_request_id=uuid.uuid4().hex;self.maintenance_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
                            self.maintenance_status.setText('增益维护优先：回执未知已收集；继续按实时条件评估，期间继续APL')
                        elif self.maintenance_layer_active:
                            self._stop_maintenance_layer('无法建立下一轮评估')
                    else:
                        self.maintenance_run.arm(configured_maintenance(self.maintenance_config),token)
                        self.maintenance_request_id=uuid.uuid4().hex;self.maintenance_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
                        self.maintenance_status.setText('回执未知已收集；继续按实时条件评估增益，旧结果仍未知')
                    return
                if layer_owned:
                    self.maintenance_input_sent=False; self.maintenance_layer_attempt=False
                    self._halt_maintenance_layer('回执无法安全关联：'+self.maintenance_receipt.reason+'；持久锁保留')
                else:
                    self.maintenance_active=False; self.maintenance_input_sent=False
                    self.maintenance_status.setText('增益维护已锁定：回执无法安全关联：'+self.maintenance_receipt.reason+'；持久锁保留')
                    self.sync_dispatch_toggle()
                return
            self.maintenance_status.setText(('增益维护优先：已发送；等待带公开事件身份的有效观察帧' if layer_owned else
                '增益维护：已发送；等待带公开事件身份的有效观察帧'))
            self.sync_dispatch_toggle(); return
        if self.maintenance_run.phase=='LOCKED' and self.maintenance_run.attempted:
            if layer_owned:
                self.maintenance_layer_attempt=False
                self._halt_maintenance_layer('输入结果未知，需人工核查；不会自动重试')
            else:
                self.maintenance_active=False
                self.maintenance_status.setText('增益维护已锁定：输入结果未知，需人工核查；不会自动重试')
                self.sync_dispatch_toggle()
            return
        if not (self.maintenance_active or self.maintenance_layer_active) or self.maintenance_run.phase!='ARMED': return
        current=self.workspace.data if isinstance(self.workspace.data,dict) else {}
        if (current.get('maintenance') or {}).get(token)!=self.maintenance_config:
            if self.maintenance_layer_active:
                self._stop_maintenance_layer('增益配置已修改')
                self.maintenance_status.setText('增益维护优先：增益配置已修改，优先层已停止；继续APL')
                return
            self.stop_maintenance(); self.maintenance_status.setText('增益配置已修改，任务已停止'); return
        if not self.protection or not self.protection.started:
            if self.maintenance_layer_active:
                self._stop_maintenance_layer('输入保护未运行'); return
            self.stop_maintenance('输入保护未运行'); self.maintenance_status.setText('增益维护：输入保护未运行'); return
        log=self.maintenance_audit
        if not log or log.error or log.stopped:
            if self.maintenance_layer_active:
                self._stop_maintenance_layer('诊断日志不可用'); return
            self.stop_maintenance(); self.maintenance_status.setText('增益任务已停止：诊断日志不可用'); return
        if self.maintenance_retry_at is not None:
            if time.monotonic()<self.maintenance_retry_at:
                self.maintenance_status.setText('增益维护：精确回执已确认；等待状态刷新后重新评估')
                return
            self.maintenance_retry_at=None
        if self.maintenance_layer_active and not self._apl_idle_for_maintenance_preemption():
            self.maintenance_layer_blocking=False
            self.maintenance_status.setText('增益维护优先：等待当前APL输入回执结清后插入')
            return
        if self.maintenance_layer_active:
            probe_now=time.monotonic()
            probe_runtime=self.cast_history.state_for_rows(self.maintenance_run.rows,probe_now,token)
            probe=self.maintenance_run.choose(fields,actions,probe_now,runtime_state=probe_runtime,
                outside_combat_allowed=self._hud_pull_window_open)
            if probe is None:
                self.maintenance_layer_blocking=False
                detail=self.maintenance_run.reason
                self.maintenance_status.setText('增益维护优先：当前无明确可派发增益，继续APL'+('；'+str(detail) if detail else ''))
                return
            self.maintenance_layer_blocking=True
        def audit(decision):
            guard=self.protection.guard if self.protection else None
            epoch=guard.epoch() if guard else None
            if type(epoch) is not int: return False
            if getattr(decision,'action_kind','spell')!='item':
                if not self.maintenance_receipt.begin(ReceiptAttempt(self.maintenance_request_id,decision.session,
                        decision.event_baseline,decision.spell_id,time.monotonic())): return False
            if not self.maintenance_journal.seal(decision,self.maintenance_request_id): return False
            self.maintenance_receipt_epoch=epoch
            return log.write('maintenance_attempt_sealed',request_id=self.maintenance_request_id,row_index=decision.row_index,
                spellID=decision.spell_id,token=decision.token,ap_session=decision.session,ap_tick=decision.tick,
                observed_at=decision.observed_at,control_revision=decision.control_revision,
                event_baseline=decision.event_baseline,manual_epoch=epoch)
        def before_send(decision):
            return persist_before_input_call(self.maintenance_journal,log,self.maintenance_request_id,
                'maintenance_input_calling',row_index=decision.row_index,spellID=decision.spell_id)
        def after_input_call(outcome,detail):
            return persist_input_outcome(self.maintenance_journal,log,self.maintenance_request_id,
                'maintenance_input_outcome',outcome,detail,row_index=self.maintenance_run.attempted_row_index,
                spellID=self.maintenance_run.attempted_spell_id)
        try:
            runtime=self.cast_history.state_for_rows(self.maintenance_run.rows,time.monotonic(),token)
            result,reason=attempt_once(self.maintenance_run,fields,actions,time.monotonic(),self.protection,self._latest_observation,time.monotonic,audit,runtime_state=runtime,before_send=before_send,after_input_call=after_input_call,outside_combat_allowed=self._hud_pull_window_open)
        except Exception as exc:
            if self.maintenance_run.attempted and not self.maintenance_run.external_call_started:
                if not settle_not_called_attempt(self.maintenance_run,self.maintenance_journal,
                        self.maintenance_request_id,'尝试期间异常，但当前调用栈确认输入器未调用'):
                    if layer_owned:
                        self.maintenance_layer_attempt=False
                        self._halt_maintenance_layer('异常后无法安全结清未调用记录')
                    else:
                        self.maintenance_active=False
                        self.maintenance_status.setText('增益维护已锁定：异常后无法安全结清未调用记录')
                        self.sync_dispatch_toggle()
                    return
            if layer_owned:
                if self.maintenance_run.external_call_started:
                    self.maintenance_layer_attempt=True
                    self._halt_maintenance_layer('内部异常 '+type(exc).__name__+'；输入结果需核查')
                else:
                    self.maintenance_layer_attempt=False
                    self._stop_maintenance_layer('内部异常 '+type(exc).__name__)
                    self.maintenance_status.setText('增益维护优先已停止：内部异常 '+type(exc).__name__)
                    self.sync_dispatch_toggle()
                return
            self.stop_maintenance(); log.write('maintenance_error',error=type(exc).__name__); self.maintenance_status.setText('增益任务已停止：内部异常 '+type(exc).__name__); return
        detail=self.maintenance_run.diagnostic
        self.maintenance_status.setText(('增益维护优先：' if layer_owned else '增益维护：')+reason+('；'+detail['category']+'：'+detail['detail'] if detail else ''))
        block=(reason,repr(detail))
        if result is None and block!=self.maintenance_last_block:
            log.write('maintenance_waiting',reason=reason,diagnostic=detail); self.maintenance_last_block=block
        if result is not None:
            self.maintenance_input_sent=result is True
            if layer_owned and self.maintenance_layer_active: self.maintenance_layer_attempt=True
            if not self.maintenance_run.external_call_started:
                settled=settle_not_called_attempt(self.maintenance_run,self.maintenance_journal,
                    self.maintenance_request_id,reason)
                if not settled:
                    if layer_owned:
                        self.maintenance_layer_attempt=False
                        self._halt_maintenance_layer('确认输入器未调用，但尝试记录无法安全结清')
                    else:
                        self.maintenance_active=False
                        self.maintenance_status.setText('增益维护已锁定：确认输入器未调用，但尝试记录无法安全结清')
                        self.sync_dispatch_toggle()
                    return
            if self.maintenance_run.persistence_failure:
                if layer_owned:
                    self.maintenance_layer_attempt=False
                    self._halt_maintenance_layer('记录或输入保护异常；输入阶段 '+self.maintenance_run.input_outcome)
                else:
                    self.maintenance_active=False
                    self.maintenance_status.setText('增益维护已暂停：记录或输入保护异常；输入阶段 '+self.maintenance_run.input_outcome+'，游戏结果仍以公开回执为准')
                    self.sync_dispatch_toggle()
                return
            if not log.write('maintenance_attempt',request_id=self.maintenance_request_id,
                    row_index=self.maintenance_run.attempted_row_index,
                    spellID=self.maintenance_run.attempted_spell_id,input_sent=result,reason=reason,
                    interface_outcome=self.maintenance_run.input_outcome,
                    input_call_started=self.maintenance_run.external_call_started,
                    interface_result_persisted=self.maintenance_run.input_outcome_persisted,
                    receipt=('NO_PUBLIC_CAST_RECEIPT' if getattr(self.maintenance_run,'attempted_action_kind',None)=='item' else 'WAITING_PUBLIC_EVENT') if result else 'NOT_CONFIRMED',diagnostic=detail):
                if layer_owned:
                    self.maintenance_layer_attempt=False
                    self._halt_maintenance_layer('结果日志写入失败；输入结果需人工核查')
                else:
                    self.maintenance_active=False
                    self.maintenance_status.setText('增益维护已锁定：结果日志写入失败；输入结果需人工核查')
                    self.sync_dispatch_toggle()
            elif result is not True:
                if self.settle_rejected_interface(self.maintenance_run,log,self.maintenance_request_id,'maintenance'):
                    self.maintenance_input_sent=False;self.maintenance_receipt=ReceiptMatcher()
                    self.maintenance_request_id=uuid.uuid4().hex;self.maintenance_retry_at=time.monotonic()+DISPATCH_FAILURE_RETRY_SECONDS
                    if layer_owned:
                        self.maintenance_layer_attempt=False
                        self.maintenance_status.setText('增益维护优先：原生发送前拒绝；已收集问题，未记成功')
                    else:
                        self.maintenance_status.setText('配置阻断：原生发送前拒绝；已收集问题，未记成功')
                    return
                if layer_owned:
                    self.maintenance_layer_attempt=False
                    if self.maintenance_run.external_call_started:
                        self._halt_maintenance_layer(self.maintenance_run.input_outcome+'；游戏结果未知，持久锁保留；需人工核查')
                    else:
                        self._stop_maintenance_layer('已确认输入器未调用；本轮未派发')
                        self.maintenance_status.setText('增益维护优先：已确认输入器未调用；本轮未派发')
                        self.sync_dispatch_toggle()
                else:
                    self.maintenance_active=False
                    if self.maintenance_run.external_call_started:
                        self.maintenance_status.setText('增益维护已锁定：'+self.maintenance_run.input_outcome+'；游戏结果未知，持久锁保留；需人工核查')
                    else:
                        self.maintenance_status.setText('增益维护已停止：已确认输入器未调用；本轮未派发')
    def _reset_preemption_session(self):
        """运行会话或代次变化时废弃所有跨帧抢占身份。"""
        self._release_predispatch('会话或控制代次变化，预派发按键结果改为待核查')
        reset=getattr(self.preemption,'reset_session',None)
        if callable(reset): reset()
        tail_reset=getattr(self.cast_tail,'reset_session',None)
        if callable(tail_reset): tail_reset()
        self.priority_owned_cast=None; self.priority_preempt_followup=None; self.preemption_last_sent=None
        self.priority_tail_intent=None
        self.priority_tail_handoff=None

    def _owned_cast_identity(self,fields):
        """只承认由本次派发并在公开事件里确认起手的当前施法。"""
        state=self.cast_history.current_cast_state()
        active=state.get('active') if state.get('known') is True else None
        if not isinstance(active,dict): return None
        spell=active.get('spellID'); token=active.get('castToken')
        owned=self.priority_owned_cast
        frame=fields.get('采集帧身份') if isinstance(fields,dict) else None
        session=frame.get('session') if isinstance(frame,dict) else None
        if not (type(spell) is int and spell>0 and type(token) is int and token>0): return None
        if not isinstance(owned,dict) or owned.get('spellID')!=spell or owned.get('token')!=token \
                or owned.get('session')!=session: return None
        return str(token)

    def _valid_preempt_followup(self,fields,now):
        """停止宏后的候选复核：目标、代次与配置行任一变化即放弃。"""
        followup=self.priority_preempt_followup
        if not isinstance(followup,dict): return None
        if now<followup.get('at',now) or now-followup['at']>=FOLLOWUP_WINDOW \
                or fields.get('目标代次')!=followup.get('target'):
            self.priority_preempt_followup=None; return None
        control=fields.get('游戏派发控制')
        generation=control.get('revision') if isinstance(control,dict) else None
        if generation!=followup.get('generation'):
            self.priority_preempt_followup=None; return None
        rows=self.priority_config[2] if isinstance(self.priority_config,tuple) and len(self.priority_config)>=3 else None
        row=rows.get(followup.get('index')) if isinstance(rows,dict) else None
        if not isinstance(row,dict) or row.get('spellID')!=followup.get('spellID'):
            self.priority_preempt_followup=None; return None
        return followup

    def _consume_preempt_followup(self,fields,now):
        """原施法结束后取回复核候选；未真正发送停止宏不进入复核。"""
        controller=self.preemption
        if getattr(controller,'followup',None) is not None:
            spell=controller.followup_candidate(fields,now)
        else:
            spell=controller.resolve_origin_end(fields,now)
        if spell is None:
            if getattr(controller,'pending',None) is not None or getattr(controller,'followup',None) is not None:
                self.priority_status.setText('优先级派发：停止宏已封存；'+
                    str(getattr(controller,'last_reason','等待原施法结束'))+'；不重复停止')
                return 'WAIT'
            return None
        controller.followup=None
        rows=self.priority_config[2] if isinstance(self.priority_config,tuple) and len(self.priority_config)>=3 else None
        matches=[]
        if isinstance(rows,dict):
            for index,row in rows.items():
                behavior=row.get('behavior') if isinstance(row,dict) else None
                if row.get('spellID')==spell and isinstance(behavior,dict) and behavior.get('preempt') is True:
                    matches.append((index,row))
        if len(matches)!=1:
            self.priority_status.setText('优先级派发：停止宏复核候选 '+str(spell)+
                ' 已失效或不唯一；放弃 followup')
            return None
        index,row=matches[0]
        control=fields.get('游戏派发控制')
        self.priority_preempt_followup={'spellID':spell,'index':index,'row':copy.deepcopy(row),
            'target':fields.get('目标代次'),'generation':control.get('revision') if isinstance(control,dict) else None,
            'at':now}
        return 'READY'

    def _handle_preemption(self,fields,selection,now):
        """返回 (是否消费本帧, 强制复核候选)；不在这里调用普通技能派发。"""
        if (self.dispatch_kind!='priority' or not self.priority_active
                or not isinstance(self.priority_config,tuple) or self.priority_group_run is not None
                or not isinstance(selection,dict)): return False,None
        forced=self._valid_preempt_followup(fields,now)
        if forced is None and (getattr(self.preemption,'pending',None) is not None
                               or getattr(self.preemption,'followup',None) is not None):
            consumed=self._consume_preempt_followup(fields,now)
            if consumed=='WAIT': return True,None
            forced=self._valid_preempt_followup(fields,now)
        if forced is not None:
            row=copy.deepcopy(forced['row'])
            selection['candidate']={'spellID':forced['spellID'],'index':forced['index'],
                                    'group':False,'row':row,'source':'preempt_followup'}
            self.priority_status.setText('优先级派发：停止宏已结束原施法；在 0.75 秒复核窗内重新求值技能 '+
                str(forced['spellID']))
            return False,forced
        candidate=selection.get('candidate')
        if not isinstance(candidate,dict) or candidate.get('group') is True: return False,None
        index=candidate.get('index')
        rows=self.priority_config[2]
        row=rows.get(index) if type(index) is int and isinstance(rows,dict) else None
        behavior=row.get('behavior') if isinstance(row,dict) else None
        if not isinstance(behavior,dict) or behavior.get('preempt') is not True: return False,None
        spell=candidate.get('spellID')
        if type(spell) is not int or spell<=0: return False,None
        guid=self._owned_cast_identity(fields)
        if guid is None: return False,None
        control=fields.get('游戏派发控制')
        generation=control.get('revision') if isinstance(control,dict) else None
        decision=self.preemption.tick(fields,now=now,stop_allowed=True,
            channel_allowed=behavior.get('preemptChannel') is True,candidate_spell=spell,
            candidate_row=row,generation=generation,dispatched_guid=guid)
        if decision is None: return False,None
        log=self.priority_audit
        if log is not None and not log.write('priority_stop_macro_sealed',origin_guid=decision.origin_guid,
                origin_spell=decision.origin_spell,candidate_spell=spell,token=decision.token,
                slot=decision.stop_slot,binding=decision.binding,serial=self.preemption.serial):
            self.preemption.pending=None
            self.preemption.last_reason='停止宏审计日志写入失败，已撤销未发送'
            self.priority_status.setText('优先级派发：'+self.preemption.last_reason)
            return True,None
        def audit(_decision,result):
            if log is not None:
                log.write('priority_stop_macro_result',origin_guid=decision.origin_guid,
                    candidate_spell=spell,serial=self.preemption.serial,
                    sent=getattr(result,'sent',False),reason=getattr(result,'reason',''))
        sent,reason=self.preemption.send_stop(decision,self.protection,audit=audit)
        self.preemption_last_sent={'spellID':spell,'origin_guid':decision.origin_guid,
                                   'serial':self.preemption.serial,'sent':sent,'reason':reason}
        self.priority_status.setText('优先级派发：'+reason+
            ('；等待原施法结束后按原候选重新求值' if sent else '；未发送，不重复停止'))
        return True,None

    def _self_chain_candidate(self,fields,rows):
        """APL 拿不到下一跳时，用当前公开精确读条技能自己作为尾部候选。

        只对配置里明确启用、连续评估、非技能组的读条技能行成立；
        精确身份与尾窗仍由 CastTailController 复核，不改主账本与抢占链。
        """
        identity=public_cast_identity(fields)
        if not isinstance(identity,tuple) or len(identity)!=4: return None,None,None
        _,sid,_,_=identity
        if type(sid) is not int or sid<=0 or sid in (5019,6603,75): return None,None,None
        if not isinstance(rows,dict): return None,None,None
        for index,row in sorted(rows.items()):
            if not isinstance(row,dict) or row.get('group') is not None: continue
            if row.get('spellID')!=sid or row.get('enabled') is False: continue
            behavior=row.get('behavior')
            if behavior is not None and (not isinstance(behavior,dict)
                                         or behavior.get('trigger','continuous')!='continuous'): continue
            candidate={'spellID':sid,'index':index,'source':'cast_self_chain'}
            return candidate,row,{'group':False,'index':index,'self_chain':True}
        return None,None,None

    def _tail_candidate(self,selection,fields,now):
        """求下一跳候选。技能组用状态副本模拟当前步骤成功后取下一项，不改真实组进度。"""
        group=self.priority_group_run
        if group is not None:
            if self.priority_group_step_index is None: return None,None,None
            try:
                trial=copy.deepcopy(group)
                if not trial.succeeded(self.priority_group_step_index): return None,None,None
                if trial.phase!='ARMED': return None,None,None
                class_token=self.priority_config[0] if isinstance(self.priority_config,tuple) else None
                runtime=self.cast_history.state_for_rows(trial.rows,now,class_token)
                runtime['priority_usage_counts']=trial.usage_counts()
                report=trial.prepare(fields,self.actions,now,runtime)
            except Exception:
                return None,None,None
            if report.get('status')!='CANDIDATE': return None,None,None
            candidate=report['candidate']
            dispatch_rows=candidate.get('dispatch_rows'); dispatch_index=candidate.get('dispatch_index')
            row=dispatch_rows.get(dispatch_index) if isinstance(dispatch_rows,dict) else None
            if not isinstance(row,dict) or row.get('group') is not None: return None,None,None
            info={'group':True,'dispatch_rows':copy.deepcopy(dispatch_rows),
                  'dispatch_index':dispatch_index,'context_rows':copy.deepcopy(candidate.get('context_rows',())),
                  'target_generation':candidate.get('target_generation'),
                  'event_sequence':candidate.get('event_sequence')}
            return candidate,row,info
        rows=self.priority_config[2] if isinstance(self.priority_config,tuple) and len(self.priority_config)>=3 else None
        candidate=selection.get('candidate') if isinstance(selection,dict) else None
        if isinstance(candidate,dict) and candidate.get('group') is not True:
            index=candidate.get('index')
            row=rows.get(index) if type(index) is int and isinstance(rows,dict) else None
            if isinstance(row,dict) and row.get('group') is None:
                info={'group':False,'index':index}
                if candidate.get('trigger') in ('edge','target','combat'):
                    info['pending_trigger']={'key':candidate.get('trigger_key'),
                        'trigger':candidate.get('trigger'),'index':index,'group':False,
                        'epoch':candidate.get('trigger_epoch'),
                        'target':candidate.get('trigger_target')}
                return candidate,row,info
        # APL 完全拿不到下一跳（含正在读条的技能被排除）时，尝试读条技能自己接自己。
        # 只在 candidate 缺失时回退；不覆盖 APL 给出的技能组等下一跳，避免压制抢占与技能组。
        if candidate is None:
            return self._self_chain_candidate(fields,rows)
        return None,None,None

    def _predispatch_block(self,reason):
        block=('predispatch',str(reason))
        if block==self.predispatch_last_block: return
        log=self.priority_audit
        if log is not None: log.write('predispatch_blocked',reason=str(reason))
        self.predispatch_last_block=block

    def _issue_predispatch(self,fields,decision,row,info,now,cast_expected):
        """在尾窗真正发下一跳按键；当前在途尝试和主账本完全不动。"""
        if self.predispatch is not None or not isinstance(self.priority_config,tuple): return False
        class_token=self.priority_config[0]
        run=SingleAttempt()
        group=bool(info and info.get('group'))
        if group:
            armed=run.arm_sequence(info['dispatch_rows'],class_token,info['dispatch_index'],
                info.get('context_rows',()),info.get('target_generation'),info.get('event_sequence'))
            usage=dict(self.priority_group_run.usage_counts()) if self.priority_group_run is not None else {}
        else:
            armed=run.arm_priority({1:copy.deepcopy(row)},class_token)
            original_index=info.get('index') if isinstance(info,dict) else None
            usage={1:self.priority_usage_counts.get(original_index,0)} if type(original_index) is int else {}
        if not armed:
            self._predispatch_block('预派发尝试封存失败：'+run.reason); return False
        request_id=uuid.uuid4().hex
        receipt=ReceiptMatcher(); journal=self.predispatch_journal; epoch={'value':None}
        decision_snapshot={'value':None}
        log=self.priority_audit
        def audit(dec):
            value=self.protection.guard.epoch() if self.protection and self.protection.guard else None
            if type(value) is not int: return False
            if not receipt.begin(ReceiptAttempt(request_id,dec.session,dec.event_baseline,
                    dec.spell_id,time.monotonic())): return False
            if not journal.seal(dec,request_id): return False
            epoch['value']=value; decision_snapshot['value']=copy.deepcopy(dec)
            return log is not None and log.write('predispatch_attempt_sealed',request_id=request_id,
                spellID=dec.spell_id,row_index=dec.row_index,ap_session=dec.session,
                ap_tick=dec.tick,event_baseline=dec.event_baseline,manual_epoch=value,group=group,
                origin_guid=decision.origin_guid,remaining=decision.remaining,serial=decision.serial)
        def before_send(dec):
            return persist_before_input_call(journal,log,request_id,'predispatch_input_calling',
                row_index=dec.row_index,spellID=dec.spell_id,group=group)
        def after_input_call(outcome,detail):
            return persist_input_outcome(journal,log,request_id,'predispatch_input_outcome',
                outcome,detail,row_index=run.attempted_row_index,
                spellID=run.attempted_spell_id,group=group)
        runtime=self.cast_history.state_for_rows(run.rows,now,class_token)
        runtime['priority_usage_counts']=usage
        if group and self.priority_group_run is not None:
            runtime['group_consumed']=set(self.priority_group_consumed)
        try:
            observed_actions=fields.get('动作目录') if isinstance(fields,dict) else None
            if not isinstance(observed_actions,list): observed_actions=self.actions
            result,reason=attempt_once(run,fields,observed_actions,now,self.protection,
                self._latest_observation,time.monotonic,audit,runtime_state=runtime,
                before_send=before_send,after_input_call=after_input_call,
                trigger_policy=None if group else self.priority_trigger_policy,
                trigger_namespace=None if group else (class_token,self.priority_config[1],'apl'),
                cast_expected=cast_expected,outside_combat_allowed=self._hud_pull_window_open)
        except Exception as exc:
            if run.attempted and not run.external_call_started:
                settle_not_called_attempt(run,journal,request_id,'预派发期间异常且输入器未调用')
            self._predispatch_block('预派发内部异常：'+type(exc).__name__); return False
        if not run.attempted or not run.external_call_started:
            if run.attempted: settle_not_called_attempt(run,journal,request_id,str(reason))
            self._predispatch_block('预派发未发出：'+str(reason)); return False
        origin_token=int(decision.origin_guid) if isinstance(decision.origin_guid,str) \
            and decision.origin_guid.isdigit() else None
        self.predispatch={'run':run,'receipt':receipt,'journal':journal,'request_id':request_id,
            'receipt_epoch':epoch['value'],'receipt_state':None,'group':group,
            'origin_token':origin_token,
            'info':copy.deepcopy(info) if isinstance(info,dict) else None,
            'row_index':run.attempted_row_index,'spellID':run.attempted_spell_id,
            'issued_at':now,'serial':decision.serial,'origin_guid':decision.origin_guid,
            'cast_expected':cast_expected,'generation':decision.generation,'target':decision.target,
            'candidate_index':info.get('index') if isinstance(info,dict) else None,
            'decision_snapshot':decision_snapshot['value']}
        self.predispatch_last_block=None
        if log is not None:
            log.write('predispatch_issued',request_id=request_id,spellID=run.attempted_spell_id,
                candidate_index=self.predispatch['candidate_index'],group=group,
                origin_guid=decision.origin_guid,origin_spell=decision.origin_spell,
                remaining=decision.remaining,lead=self.cast_tail.lead,serial=decision.serial,
                interface_accepted=result is True,reason=reason)
        self.priority_status.setText('优先级派发：读条剩余 '+format(decision.remaining,'.3f')+
            ' 秒已提前发出候选 '+str(run.attempted_spell_id)+'；独立跟踪回执')
        return True

    def _sync_cast_tail_handoff(self,fields,selection,now):
        """方案E预热：读条建立即只读冻结候选与精确 wakeAt；身份/代次/目标任一变化即失效重算。

        对齐原版 PrepareHandoff：候选在尾窗之前用只读方式算出并冻结，
        唤醒帧只比公开时钟、不再实时重算候选，避免尾窗内 APL 抖动导致
        “候选现算失败→退回强制派发”。不发布输入、不改主账本与抢占状态。
        """
        identity=public_cast_identity(fields)
        if not isinstance(identity,tuple) or len(identity)!=4:
            self.priority_tail_handoff=None; return None
        kind,spell,start_ms,end_ms=identity
        if kind not in ('cast','channel'):
            self.priority_tail_handoff=None; return None
        guid=self._owned_cast_identity(fields)
        if guid is None:
            self.priority_tail_handoff=None; return None
        control=fields.get('游戏派发控制')
        generation=control.get('revision') if isinstance(control,dict) else None
        target=fields.get('目标代次')
        key=(guid,kind,spell,start_ms,end_ms,generation,target)
        handoff=self.priority_tail_handoff
        if isinstance(handoff,dict) and handoff.get('key')==key \
                and isinstance(handoff.get('candidate'),dict):
            return handoff  # 冻结候选复用：身份未变，中间帧不再重算
        candidate,row,info=self._tail_candidate(selection,fields,now)
        if candidate is None:
            self.priority_tail_handoff=None; return None
        wake_at=end_ms/1000.0-self.cast_tail.lead
        self.priority_tail_handoff={'key':key,'candidate':candidate,
            'row':copy.deepcopy(row),'info':copy.deepcopy(info),
            'origin_guid':guid,'origin_spell':spell,'kind':kind,
            'start_ms':start_ms,'end_ms':end_ms,'wake_at':wake_at,
            'generation':generation,'target':target,'prepared_at':now}
        log=self.priority_audit
        if log is not None:
            log.write('cast_tail_handoff_prepared',origin_guid=guid,origin_spell=spell,
                candidate_spell=candidate.get('spellID'),wake_in=round(wake_at-now,3),
                kind=kind)
        return self.priority_tail_handoff

    def _arcane_predispatch_gate(self,fields,now,candidate,info):
        """奥冲前瞻门槛（2026-12-18 确认）。

        下一跳候选是带 400573 层数条件的奥冲行时，用前瞻层数判定：
        前瞻 = 真值 +（当前在读技能是奥冲 ? 1 : 0）；达配置上限则不预派该奥冲，
        用 excluded_spell_id 重跑 APL 取下一个非奥冲候选。不写回真值、不建链。
        返回 (candidate,row,info)；row 为 None 表示门槛未触发；
        返回 None 表示达上限且无替代技能——放弃本次预派，绝不预派第 3 发奥冲。
        """
        rows=self.priority_config[2] if isinstance(self.priority_config,tuple) and len(self.priority_config)>=3 else None
        if not isinstance(rows,dict) or not isinstance(candidate,dict): return candidate,None,None
        from arcane_stack_window import predispatch_cap, predicted_stack
        cap,arcane_id=predispatch_cap(rows)
        if cap is None or arcane_id is None or candidate.get('spellID')!=arcane_id:
            return candidate,None,None
        identity=public_cast_identity(fields)
        reading=identity[1] if isinstance(identity,tuple) and len(identity)>=2 else None
        window=getattr(self,'arcane_stack_window',None)
        predicted=predicted_stack(window,reading,arcane_id)
        if predicted<cap:
            return candidate,None,None
        # 用户 2026-12-20 裁定：不设 18 秒到期抑制态；仅前瞻层数达上限才
        # 排除奥冲行重跑 APL，取下一个非奥冲候选。0 层按 0 层策略正常放行。
        runtime=self.cast_history.state_for_rows(rows,now,
            self.priority_config[0] if isinstance(self.priority_config,tuple) else None)
        runtime['arcane_stack_window']=window
        runtime['group_consumed']=self.priority_group_consumed
        report=preview_priority(rows,fields,now,runtime,
            trigger_policy=self.priority_trigger_policy,observe_triggers=False,
            trigger_namespace=((self.priority_config[0],self.priority_config[1],'apl')
                if isinstance(self.priority_config,tuple) else None),
            excluded_spell_id=arcane_id)
        log=self.priority_audit
        if log is not None:
            log.write('predispatch_arcane_cap',reading_spell=reading,predicted=predicted,cap=cap,
                excluded_spell=arcane_id,
                next_spell=(report.get('candidate') or {}).get('spellID'))
        reason='奥冲前瞻层数 '+str(predicted)+' 达上限 '+str(cap)+'，跳过奥冲改走下一技能'
        self._predispatch_block(reason)
        alt=report.get('candidate')
        if not isinstance(alt,dict):
            return None  # 达上限且无替代技能：放弃预派，绝不放第 3 发奥冲
        # 用替代候选构造 row/info（非技能组行）。
        index=alt.get('index')
        alt_row=rows.get(index) if type(index) is int else None
        if not isinstance(alt_row,dict) or alt_row.get('group') is not None:
            return None
        alt_info={'group':False,'index':index}
        if alt.get('trigger') in ('edge','target','combat'):
            alt_info['pending_trigger']={'key':alt.get('trigger_key'),'trigger':alt.get('trigger'),
                'index':index,'group':False,'epoch':alt.get('trigger_epoch'),
                'target':alt.get('trigger_target')}
        # 把替换写回冻结候选：后续帧复用同一 handoff 时直接拿到已 gated 的候选，
        # 避免每帧重跑 APL，也保证审计与实发一致。
        handoff=getattr(self,'priority_tail_handoff',None)
        if isinstance(handoff,dict) and handoff.get('candidate',{}).get('spellID')==arcane_id:
            handoff['candidate']=alt
            handoff['row']=copy.deepcopy(alt_row)
            handoff['info']=copy.deepcopy(alt_info)
        return alt,alt_row,alt_info

    def _prepare_cast_tail(self,fields,selection,now):
        """方案E：预热候选与到点发键解耦；只在精确 wakeAt 之后才请求下一跳。

        方案C：技能组不进入尾窗预派发。组内/跨轮步骤只能由精确成功后推进
        （list_loop.ListLoopRun.succeeded / PromoteQueuedRound），预派发用状态副本
        模拟下一项会在提升时丢失真实组游标，故显式拒绝。普通 continuous、
        一次性（edge/combat，额度由 trigger_policy 复核）与自接续不受影响。
        """
        if (self.dispatch_kind!='priority' or not self.priority_active
                or self.priority_tail_intent is not None or not isinstance(self.priority_config,tuple)
                or self.priority_group_run is not None): return False
        handoff=self._sync_cast_tail_handoff(fields,selection,now)
        if handoff is None: return False
        # 精确时间轴：wake_at = endMS/1000 - lead。未到点只预热、不发键。
        if now<handoff['wake_at']: return False
        candidate=handoff['candidate']; row=handoff['row']; info=handoff['info']
        gated=self._arcane_predispatch_gate(fields,now,candidate,info)
        if gated is None:
            # 达上限且无下一技能：本次不预派，清掉冻结 handoff 以便下一帧重算。
            self.priority_tail_handoff=None
            return False
        candidate,gate_row,gate_info=gated
        if gate_row is not None:
            row=gate_row; info=gate_info
        spell=candidate.get('spellID')
        guid=handoff['origin_guid']
        decision=self.cast_tail.tick(fields,now=now,candidate_spell=spell,candidate_row=row,
            generation=handoff['generation'],target=handoff['target'],dispatched_guid=guid)
        if decision is None: return False
        cast_expected=(decision.kind,decision.origin_spell,decision.start_ms,decision.end_ms)
        if self.predispatch is None:
            self._issue_predispatch(fields,decision,row,info,now,cast_expected)
        if self.predispatch is not None:
            self.priority_tail_handoff=None
            return True
        intent={'spellID':spell,'index':candidate.get('index'),'row':copy.deepcopy(row),
                'origin_guid':decision.origin_guid,'origin_spell':decision.origin_spell,
                'cast_expected':cast_expected,'generation':decision.generation,'target':decision.target,
                'at':now,'expires_at':now+FOLLOWUP_WINDOW,'serial':decision.serial,
                'group':bool(info and info.get('group')),'info':info}
        self.priority_tail_intent=intent
        self.priority_tail_handoff=None
        log=self.priority_audit
        if log is not None:
            log.write('priority_cast_tail_ready',request_id=self.priority_request_id,
                origin_guid=decision.origin_guid,origin_spell=decision.origin_spell,
                candidate_spell=spell,remaining=decision.remaining,serial=decision.serial)
        self.priority_status.setText('优先级派发：读条尾部 '+format(decision.remaining,'.3f')+
            ' 秒已确认候选 '+str(spell)+'；提前派发不可用，等待上一条精确终态后派发')
        return True

    def _release_predispatch(self,reason):
        """停止或暂停时结清独立预派发记录；已发出的输入只记为待核查。"""
        pending=self.predispatch
        if not isinstance(pending,dict): return True
        log=self.priority_audit
        if pending['receipt'].state in ('SUCCEEDED','FAILED'):
            self._settle_predispatch_orphan()
            return self.predispatch is None
        if pending['run'].external_call_started:
            deferred=pending['journal'].defer_unconfirmed(pending['request_id'],reason,
                {'failure_code':pending['receipt'].failure_code,
                 'receipt':pending['receipt'].diagnostic_fields()})
            if not deferred: return False
        elif not settle_not_called_attempt(pending['run'],pending['journal'],
                pending['request_id'],reason):
            return False
        if log is not None:
            log.write('predispatch_released',request_id=pending['request_id'],reason=reason,
                spellID=pending['spellID'])
        self.predispatch=None; return True

    def _observe_predispatch(self,fields,event_state,identity,now):
        """预派发回执独立观察；前序未结清前绝不接管主状态。"""
        pending=self.predispatch
        if not isinstance(pending,dict): return
        receipt=pending['receipt']
        if receipt.state in ('SUCCEEDED','FAILED','AMBIGUOUS'):
            self._settle_predispatch_orphan(); return
        if receipt.state!='PENDING' or not isinstance(event_state,dict) or not isinstance(identity,int): return
        epoch=(self.protection.guard.epoch() if self.protection and self.protection.guard else None)
        manual_clear=type(epoch) is int and epoch==pending['receipt_epoch']
        log=self.priority_audit
        try:
            matches=receipt.observe(identity,event_state.get('事件',()),True,
                (manual_clear if self.app_settings.get('diagnostic_manual_receipt_guard',False) else True),
                event_state.get('身份版本'),event_state.get('序号'),
                unstarted_terminal_allowed=manual_clear,observed_at=now,
                ignore_unstarted_tokens={pending['origin_token']} if pending.get('origin_token') else None)
        except Exception:
            return
        new_state=(receipt.state,receipt.reason)
        if new_state!=pending['receipt_state']:
            persist_receipt_state(log,'predispatch_receipt_state',request_id=pending['request_id'],
                state=new_state[0],reason=new_state[1],matches=matches,
                manual_input_unchanged=manual_clear,**receipt.diagnostic_fields())
            pending['receipt_state']=new_state
        interpretation=interpret_observation(matches,receipt)
        if interpretation.terminal:
            pending['terminal']=(interpretation.terminal,interpretation.observed)
            if log is not None:
                log.write('predispatch_terminal_before_promotion',request_id=pending['request_id'],
                    terminal=interpretation.terminal,spellID=pending['spellID'],
                    basis=interpretation.basis)

    def _settle_predispatch_orphan(self):
        """已发出但未能接管主状态的按键仍结清回执，不留未核查记录。"""
        pending=self.predispatch
        if not isinstance(pending,dict): return
        receipt=pending['receipt']; log=self.priority_audit
        if receipt.state in ('SUCCEEDED','FAILED'):
            status=receipt.state
            observed=pending.get('terminal',(None,None))[1] or {'status':'OBSERVED_'+status,
                'spellID':pending['spellID'],'basis':'PRE_DISPATCH_ORPHAN'}
            settled=persist_receipt_resolution(pending['journal'],log,pending['request_id'],
                status,observed,'predispatch_resolved',spellID=pending['spellID'],
                group=pending['group'],orphan=True)
            if settled and status=='SUCCEEDED' and self.priority_config:
                self.cast_history.mark_strategy_success(self.priority_config[0],pending['spellID'])
            if settled:
                if log is not None:
                    log.write('predispatch_orphan_cleared',request_id=pending['request_id'],
                        terminal=status,spellID=pending['spellID'],group=pending['group'])
                self.predispatch=None
            return
        if receipt.state=='AMBIGUOUS':
            deferred=pending['journal'].defer_unconfirmed(pending['request_id'],
                receipt.reason,{'failure_code':receipt.failure_code,'receipt':receipt.diagnostic_fields()})
            if log is not None:
                log.write('predispatch_ambiguous',request_id=pending['request_id'],
                    reason=receipt.reason,deferred=deferred)
            if deferred: self.predispatch=None

    def _promote_predispatch(self,fields,now):
        """前序终态结清后，把预派发尝试提升为主在途尝试；失败时仍继续独立跟踪。"""
        pending=self.predispatch
        if not isinstance(pending,dict): return False
        receipt=pending['receipt']; log=self.priority_audit
        if receipt.state!='PENDING':
            self._settle_predispatch_orphan(); return False
        control=fields.get('游戏派发控制')
        generation=control.get('revision') if isinstance(control,dict) else None
        if fields.get('目标代次')!=pending['target'] or generation!=pending['generation']:
            if log is not None:
                log.write('predispatch_orphan_reason',request_id=pending['request_id'],
                    reason='目标或控制代次已变化，预派发按键继续跟踪但不接管策略')
            pending['orphan']=True; return False
        rows=pending['info'].get('dispatch_rows') if isinstance(pending.get('info'),dict) else None
        if isinstance(rows,dict):
            row=rows.get(pending['info'].get('dispatch_index'))
        else:
            configured=self.priority_config[2] if isinstance(self.priority_config,tuple) else None
            row=configured.get(pending['candidate_index']) if isinstance(configured,dict) else None
        if not isinstance(row,dict) or row.get('spellID')!=pending['spellID']:
            if log is not None:
                log.write('predispatch_orphan_reason',request_id=pending['request_id'],
                    reason='候选配置行已变化，预派发按键继续跟踪但不接管策略')
            pending['orphan']=True; return False
        # 方案D：身份交换校验——对齐原版 SequenceSucceeded 的 guid==originGUID 防护。
        # 预派发回执若锁定到原施法 token，说明这次预派发并没有真正起手，
        # 绝不能拿原施法的成功来冒充预派发成功并接管主账本（否则双发/错配）。
        origin_token=pending.get('origin_token')
        cast_token=getattr(receipt,'cast_token',None)
        if type(origin_token) is int and type(cast_token) is int and cast_token==origin_token:
            if log is not None:
                log.write('predispatch_orphan_reason',request_id=pending['request_id'],
                    reason='预派发回执锁定到原施法 token，原施法成功不能证明预派发起手')
            pending['orphan']=True; return False
        transferred=False
        try:
            transfer=getattr(self.maintenance_journal,'transfer_in',None)
            if callable(transfer):
                transferred=transfer(pending['journal'],pending['request_id']) is True
            else:
                snapshot=pending.get('decision_snapshot')
                transferred=(snapshot is not None and self.maintenance_journal.seal(
                    snapshot,pending['request_id']) is True)
                if transferred:
                    mark=getattr(pending['journal'],'resolve_transferred',None)
                    if callable(mark): mark(pending['request_id'])
        except Exception:
            transferred=False
        if not transferred:
            if log is not None:
                log.write('predispatch_transfer_failed',request_id=pending['request_id'],
                    reason='预派发尝试无法接管主尝试账本，继续独立跟踪')
            pending['orphan']=True; return False
        self.priority_run=pending['run']; self.priority_receipt=receipt
        self.priority_request_id=pending['request_id']
        self.priority_receipt_epoch=pending['receipt_epoch']
        self.priority_receipt_state=pending['receipt_state']
        self.priority_row_index=pending['row_index']; self.priority_input_sent=True
        self.priority_predispatch_step=(pending['info'] or {}).get('dispatch_index') if pending['group'] else None
        # 一次性（边沿/每战斗）技能的额度在成功终态时消费；预派发提升为主尝试时
        # 必须带上触发身份，否则该技能的触发额度不会被记录，可能重复触发。
        promoted_trigger=(pending['info'] or {}).get('pending_trigger') if isinstance(pending.get('info'),dict) else None
        if isinstance(promoted_trigger,dict):
            self.priority_pending_trigger=copy.deepcopy(promoted_trigger)
        self.predispatch=None; self.predispatch_last_block=None
        if log is not None:
            log.write('predispatch_promoted',request_id=self.priority_request_id,
                spellID=self.priority_run.attempted_spell_id,row_index=self.priority_row_index,
                group=pending['group'],origin_guid=pending['origin_guid'],serial=pending['serial'])
        self.priority_status.setText('优先级派发：预派发按键 '+str(self.priority_run.attempted_spell_id)+
            ' 已接管在途回执，等待精确终态')
        return True

    def _consume_tail_intent(self,fields,now):
        """原施法终态已结清后，在 0.75 秒内复核身份并强制派发原候选。"""
        intent=self.priority_tail_intent
        if not isinstance(intent,dict): return None
        if now<intent['at'] or now>=intent['expires_at'] or fields.get('目标代次')!=intent.get('target'):
            self.priority_tail_intent=None; return None
        control=fields.get('游戏派发控制')
        generation=control.get('revision') if isinstance(control,dict) else None
        if generation!=intent.get('generation'):
            self.priority_tail_intent=None; return None
        info=intent.get('info') if isinstance(intent.get('info'),dict) else None
        if info and info.get('group'):
            rows=info.get('dispatch_rows')
            row=rows.get(info.get('dispatch_index')) if isinstance(rows,dict) else None
        else:
            rows=self.priority_config[2] if isinstance(self.priority_config,tuple) and len(self.priority_config)>=3 else None
            row=rows.get(intent.get('index')) if isinstance(rows,dict) else None
        if not isinstance(row,dict) or row.get('spellID')!=intent.get('spellID'):
            self.priority_tail_intent=None; return None
        active=public_cast_identity(fields)
        if active is not None and active==intent.get('cast_expected'):
            return None
        self.priority_tail_intent=None
        return {'spellID':intent['spellID'],'index':intent['index'],'row':copy.deepcopy(row),
                'cast_expected':intent['cast_expected'],'serial':intent['serial'],
                'origin_guid':intent['origin_guid'],'group':bool(info and info.get('group'))}

    def _handle_tail_dispatch(self,fields,selection,now):
        forced=self._consume_tail_intent(fields,now)
        if forced is not None:
            selection['candidate']={'spellID':forced['spellID'],'index':forced['index'],
                                    'group':False,'row':forced['row'],'source':'cast_tail'}
            self.priority_status.setText('优先级派发：读条尾部候选 '+str(forced['spellID'])+
                ' 已通过身份复核；立即派发')
            return False,forced
        if (self.preemption.pending is not None or self.preemption.followup is not None
                or self.priority_preempt_followup is not None): return False,None
        self._prepare_cast_tail(fields,selection,now)
        return False,None

    def update_priority_combat_lifecycle(self,fields):
        if not isinstance(fields,dict): return True
        frame=fields.get('采集帧身份')
        session=frame.get('session') if isinstance(frame,dict) else None
        combat=fields.get('战斗')
        if type(session) is not int: return True
        if self.priority_combat_session is not None and session!=self.priority_combat_session:
            self.priority_combat_session=session
            self.priority_combat_state=None
            # 会话重建会令目标代次重新计数；会话变化本身不证明目标变化。
            self.priority_target_generation=None
            self.priority_target_rebase_pending=True
            if self.dispatch_kind=='priority':
                self._reset_preemption_session()
                self.priority_trigger_policy.invalidate_combat_context()
                unresolved=(self.priority_run.attempted or self.maintenance_journal.exists())
                if unresolved:
                    if self.priority_group_run is not None: self.priority_group_run.require_session_review(fields)
                    self.pause_priority('AP 会话变化；输入尝试保留待人工核查')
                    self.priority_status.setText('优先级派发已暂停：AP 会话变化且存在未决尝试；核查后可继续原步骤')
                    return False
                if self.priority_group_run is not None:
                    self.priority_group_run.require_session_review(fields)
                    self.pause_priority('AP 会话变化；技能组目标上下文待人工核查')
                    self.priority_status.setText('优先级派发已暂停：AP 会话变化，技能组目标代次已重置；核查后才能继续')
                    return False
                if self.priority_active and self.priority_config:
                    if not self.priority_run.arm_priority(self.priority_config[2],self.priority_config[0]):
                        self.pause_priority('AP 会话变化后无法重建当前候选')
                        return False
                    self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
                    self.priority_receipt_epoch=None; self.priority_receipt_state=None
                    self.priority_input_sent=False; self.priority_retry_at=None
                if self.priority_audit and not self.priority_audit.write('priority_observation_session_changed',
                        session=session,note='仅重置观察流身份；保留运行意图、触发额度、成功历史和已保存方案'):
                    self.pause_priority('AP 会话变化且审计日志不可用')
                    return False
                self.priority_status.setText('优先级派发：AP 会话已变化；策略历史保留，等待下一帧连续观察')
                return False
            return True
        self.priority_combat_session=session
        if combat not in (0,1) or type(combat) is not int: return True
        current=bool(combat)
        self.priority_usage_counts=reset_combat_usage_on_entry(
            self.priority_config[2] if self.priority_config else {},
            self.priority_usage_counts,self.priority_combat_state,current)
        self.priority_combat_state=current
        return True

    def observe_priority_target_generation(self,fields):
        """只接受当前新鲜 Format 10 帧里的公开目标代次。"""
        if not (self.priority_active or self.priority_paused_config is not None
                or self.priority_run.attempted or self.maintenance_journal.exists()):
            return False
        if not isinstance(fields,dict): return False
        frame=fields.get('采集帧身份')
        if not isinstance(frame,dict): return False
        session=frame.get('session'); stamp=frame.get('observed_at')
        generation=fields.get('目标代次')
        now=time.monotonic()
        if (type(session) is not int or session!=self.priority_combat_session
                or type(stamp) not in (int,float) or not math.isfinite(stamp)
                or now<stamp or now-stamp>.5
                or type(generation) is not int or not 0<=generation<=0xFFFFFFFF):
            return False
        previous=self.priority_target_generation
        self.priority_target_generation=generation
        if previous is None:
            if self.priority_target_rebase_pending:
                # 仅重绑目标代次基线；旧组消费记录继续保留，避免把 AP 会话重建当作目标切换。
                self.priority_group_consumed_target=generation
                self.priority_target_rebase_pending=False
            return False
        if generation==previous: return False
        self.priority_target_change_pending=generation
        self.priority_group_consumed_target=reconcile_group_consumed_target(
            self.priority_group_consumed,previous,generation)
        if self.priority_audit and not self.priority_audit.write('priority_target_generation_changed',
                previous=previous,current=generation,
                note='仅接受同一 AP 会话内的新鲜公开代次；不将代次当作目标实体身份'):
            self.pause_priority('目标变化已观察，但审计日志不可用')
            self.priority_status.setText('优先级派发已暂停：目标变化审计日志不可用')
        return True

    def apply_priority_target_boundary(self):
        """按原版 TargetChanged/ClearUsage 清空目标作用域历史；人工内置 CD 保留。"""
        target=self.priority_target_change_pending
        if target is None: return False
        if self.priority_group_run is not None or self.priority_run.attempted or self.maintenance_journal.exists():
            return False
        class_token=self.priority_config[0] if isinstance(self.priority_config,tuple) and self.priority_config else None
        self.priority_trigger_policy=TriggerPolicyState()
        self.priority_pending_trigger=None
        self.priority_usage_counts={}
        if class_token:
            self.cast_history.begin_runtime(class_token)
        self.priority_group_consumed_target=target
        self.priority_row_index=None
        self.priority_retry_at=None
        self.priority_last_block=None
        self.priority_target_change_pending=None
        if self.priority_active and self.priority_config:
            candidate=SingleAttempt()
            if not candidate.arm_priority(self.priority_config[2],self.priority_config[0]):
                self.pause_priority('目标变化后无法重新建立优先级观察状态')
                return True
            self.priority_run=candidate
            self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
            self.priority_receipt_epoch=None; self.priority_receipt_state=None
            self.priority_input_sent=False
        if self.priority_audit and not self.priority_audit.write('priority_target_history_reconciled',
                target_generation=target,history='触发额度、使用额度和精确成功已清；人工内置 CD 保留'):
            self.pause_priority('目标变化历史已重置，但审计日志不可用')
            self.priority_status.setText('优先级派发已暂停：目标变化历史重置后审计日志不可用')
            return True
        self.priority_status.setText('优先级派发：已确认目标代次变化；目标作用域历史已清，人工内置 CD 保留')
        return True

    def _confirm_auto_attack(self,fields,manual_clear):
        confirmer=getattr(self,'attack_confirmation',None)
        if (confirmer is None or self.dispatch_kind!='priority' or self.priority_group_run is not None
                or self.priority_run.attempted_spell_id!=6603 or not self.priority_run.external_call_started
                or self.priority_run.input_outcome!='INTERFACE_ACCEPTED_GAME_PENDING'
                or self.priority_receipt.state!='PENDING'): return False
        receipt=confirmer.observe(self.priority_request_id,fields,time.monotonic(),manual_clear)
        if receipt is None:return False
        log=self.priority_audit
        if not log or not log.write('priority_auto_attack_state_confirmed',request_id=self.priority_request_id,
                receipt=receipt,note='公开攻击状态由关闭变为开启；不记作施法成功，不更新成功历史或技能组计数'):
            self.retry_unconfirmed_dispatch('攻击状态确认日志写入失败，保留核查');return True
        if not self.maintenance_journal.resolve_action_active(self.priority_request_id,receipt):
            self.retry_unconfirmed_dispatch('攻击状态记录无法结清，保留核查');return True
        self.issue_collector.mark_resolved(self.priority_request_id)
        self.priority_input_sent=False
        self.priority_run=SingleAttempt()
        if self.priority_active and self.priority_config and self.saved_run_configuration_matches('priority'):
            self.priority_run.arm_priority(self.priority_config[2],self.priority_config[0])
        self.priority_receipt=ReceiptMatcher();self.attack_confirmation=None
        self.priority_pending_trigger=None;self.priority_retry_at=None
        self.priority_status.setText('自动攻击已由公开状态确认开启；不是施法成功回执，继续按既有门禁重评')
        return True

    def tick_priority(self,fields,actions):
        if self.dispatch_kind!='priority': return
        if not self.update_priority_combat_lifecycle(fields): return
        if self.priority_active and self.priority_config and self.current_class is None:
            self.priority_status.setText('优先级派发：实时职业身份未知；保留意图并等待有效公开身份')
            return
        if self.priority_active and self.priority_config and self.current_class!=self.priority_config[0]:
            self.stop_priority('已确认的实时职业变化'); return
        self.observe_priority_target_generation(fields)
        if (self.priority_target_change_pending is not None and self.priority_group_run is None
                and not self.priority_run.attempted and not self.maintenance_journal.exists()):
            self.apply_priority_target_boundary()
            return
        # 回执分支在本帧运行意图可能已因模式/焦点/观察生命周期变化而关闭；
        # 这些局部量必须始终存在，否则 PENDING 晚到终态会触发 UnboundLocalError。
        observed_at=time.monotonic()
        class_token=self.priority_config[0] if self.priority_config else None
        namespace=(class_token,self.priority_config[1],'apl') if self.priority_config else None
        runtime=self.cast_history.state_for_rows(self.priority_config[2],observed_at,class_token) if self.priority_config else {}
        runtime['group_consumed']=self.priority_group_consumed
        if self.priority_active:
            observed_at=time.monotonic()
            target_generation=fields.get('目标代次') if isinstance(fields,dict) else None
            self.priority_group_consumed_target=reconcile_group_consumed_target(
                self.priority_group_consumed,self.priority_group_consumed_target,target_generation)
            class_token=self.priority_config[0] if self.priority_config else None
            namespace=(class_token,self.priority_config[1],'apl') if self.priority_config else None
            runtime=self.cast_history.state_for_rows(self.priority_config[2],observed_at,class_token) if self.priority_config else {}
            runtime['group_consumed']=self.priority_group_consumed
            runtime['arcane_stack_window']=self.arcane_stack_window
            observe_priority_edges(self.priority_config[2] if self.priority_config else {},fields,
                                   observed_at,self.priority_trigger_policy,runtime,namespace)
            if self.priority_group_run is not None:
                group_runtime=self.cast_history.state_for_rows(self.priority_group_run.rows,observed_at,class_token)
                self.priority_group_run.observe_edges(fields,observed_at,group_runtime)
        if self.priority_run.phase=='LOCKED' and self.priority_input_sent:
            event_state=fields.get('施法事件观察') if isinstance(fields,dict) else None
            frame=fields.get('采集帧身份') if isinstance(fields,dict) else None
            epoch=(self.protection.guard.epoch() if self.protection and self.protection.guard else None)
            manual_clear=type(epoch) is int and epoch==self.priority_receipt_epoch
            identity=frame.get('session') if isinstance(frame,dict) else None
            if isinstance(event_state,dict) and isinstance(identity,int):
                result=self.priority_receipt.observe(identity,event_state.get('事件',()),True,(manual_clear if self.app_settings.get('diagnostic_manual_receipt_guard',False) else True),
                    event_state.get('身份版本'),event_state.get('序号'),
                    unstarted_terminal_allowed=manual_clear,observed_at=time.monotonic())
                self._observe_predispatch(fields,event_state,identity,time.monotonic())
                if (self.priority_input_sent and self.priority_receipt.state=='PENDING'
                        and type(self.priority_receipt.cast_token) is int and identity is not None):
                    self.priority_owned_cast={'spellID':self.priority_run.attempted_spell_id,
                        'token':self.priority_receipt.cast_token,'session':identity}
                if (self.priority_receipt.state=='PENDING' and self.priority_group_run is None
                        and not self.hud_single_shot
                        and self.priority_config and self.protection and self.protection.started):
                    try:
                        pending_now=time.monotonic()
                        runtime['arcane_stack_window']=self.arcane_stack_window
                        runtime['arcane_gate_truth']=True
                        pending_selection=preview_priority(self.priority_config[2],fields,pending_now,runtime,
                            trigger_policy=self.priority_trigger_policy,observe_triggers=False,
                            trigger_namespace=namespace)
                        consumed,_forced=self._handle_preemption(fields,pending_selection,pending_now)
                        if consumed: return
                        if self._prepare_cast_tail(fields,pending_selection,pending_now): return
                    except Exception as exc:
                        if self.priority_audit:
                            self.priority_audit.write('priority_lifecycle_preview_error',
                                error=type(exc).__name__,request_id=self.priority_request_id)
                if self._confirm_auto_attack(fields,manual_clear): return
                if (self.priority_run.attempted_spell_id==6603 and self.priority_receipt.state=='PENDING'
                        and fields.get('自动攻击状态') is True and manual_clear is not True):
                    self.priority_receipt.reason='自动攻击公开为开启，但人工操作已变化；不能将状态变化归因本次输入'
                new_state=(self.priority_receipt.state,self.priority_receipt.reason)
                if new_state!=self.priority_receipt_state:
                    if not persist_receipt_state(self.priority_audit,'priority_receipt_state',
                        request_id=self.priority_request_id,
                        state=new_state[0],reason=new_state[1],event_sequence=event_state.get('序号'),
                        matches=result,manual_input_unchanged=manual_clear,
                        auto_attack_state=fields.get('自动攻击状态'),
                        auto_attack_source=fields.get('自动攻击状态来源','UNKNOWN'),
                        **self.priority_receipt.diagnostic_fields()):
                        self.retry_unconfirmed_dispatch('回执状态日志写入失败；持久尝试保留待核查',
                            event_state.get('序号'))
                        return
                    self.priority_receipt_state=new_state
                interpretation=interpret_observation(result,self.priority_receipt)
                if interpretation.terminal:
                    self.priority_owned_cast=None
                    observed=interpretation.observed
                    terminal=interpretation.terminal
                    if not persist_receipt_resolution(self.maintenance_journal,self.priority_audit,
                            self.priority_request_id,terminal,observed,'priority_attempt_resolved',
                            row_index=self.priority_row_index,group_index=self.priority_group_index,
                            re_evaluate_from='priority_top' if terminal=='SUCCEEDED' or self.priority_group_run is None else 'group_current_step'):
                        self.retry_unconfirmed_dispatch('精确回执已观察，但终态日志或持久记录结清失败；待人工核查',
                            event_state.get('序号'))
                        return
                    self.issue_collector.mark_resolved(self.priority_request_id)
                    if terminal=='SUCCEEDED' and type(self.priority_row_index) is int:
                        row=(self.priority_config[2].get(self.priority_row_index) if self.priority_config else None)
                        if isinstance(row,dict) and row.get('usagePolicy','always') in ('combat','target'):
                            self.priority_usage_counts[self.priority_row_index]=self.priority_usage_counts.get(self.priority_row_index,0)+1
                    pending_trigger=self.priority_pending_trigger
                    had_group=self.priority_group_run is not None
                    group_index=self.priority_group_index
                    group_finished=False; group_completed=False
                    if terminal=='SUCCEEDED' and had_group:
                        adopted_step=getattr(self,'priority_predispatch_step',None)
                        if adopted_step is not None and adopted_step!=self.priority_group_step_index:
                            # 前序失败时预派发按键仍按用户口径继续跟踪；它的成功不推进技能组序号。
                            self.priority_audit.write('priority_predispatch_orphan_success',
                                spellID=observed.get('spellID'),adopted_step=adopted_step,
                                current_step=self.priority_group_step_index)
                        elif not self.priority_group_run.succeeded(self.priority_group_step_index):
                            self.priority_active=False
                            self.priority_audit.write('priority_group_progress_error',reason=self.priority_group_run.reason,
                                group_index=self.priority_group_index,step_index=self.priority_group_step_index)
                            self.priority_status.setText('优先级派发已停止：技能组成功回执与当前步骤不匹配')
                            return
                        if self.priority_group_run.phase=='COMPLETED':
                            group_finished=True
                            group_terminal=self.priority_group_run.last_group_terminal
                            group_finished=(isinstance(group_terminal,dict)
                                and group_terminal.get('finished') is True
                                and group_terminal.get('parent_index')==1)
                            group_completed=(group_finished and group_terminal.get('completed') is True)
                            if group_finished and type(self.priority_group_index) is int:
                                self.priority_group_consumed.add(self.priority_group_index)
                    if terminal=='SUCCEEDED' and self.priority_config:
                        self.cast_history.mark_strategy_success(self.priority_config[0],observed.get('spellID'))
                    consume_trigger=(terminal=='SUCCEEDED' and isinstance(pending_trigger,dict)
                        and ((had_group and group_completed and pending_trigger.get('group') is True
                              and pending_trigger.get('index')==group_index)
                             or (not had_group and pending_trigger.get('group') is not True
                                 and type(pending_trigger.get('index')) is int)))
                    if consume_trigger and not self.priority_trigger_policy.succeeded(
                            pending_trigger.get('key'),pending_trigger.get('trigger'),
                            epoch=pending_trigger.get('epoch'),target=pending_trigger.get('target')):
                        self.priority_active=False; self.priority_input_sent=False; self.priority_run.stop()
                        if self.priority_audit: self.priority_audit.write('priority_trigger_state_error',index=pending_trigger.get('index'))
                        self.priority_status.setText('优先级派发已锁定：精确成功已确认，但无法安全保存条件触发额度')
                        return
                    if consume_trigger:
                        if self.priority_audit: self.priority_audit.write('priority_trigger_consumed',index=pending_trigger.get('index'),trigger=pending_trigger.get('trigger'))
                        self.priority_pending_trigger=None
                    if group_finished:
                        if self.priority_audit:
                            self.priority_audit.write('priority_group_completed',group_index=self.priority_group_index,
                                successful_groups=self.priority_group_run.completed_groups)
                        self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
                        if not group_completed and isinstance(self.priority_pending_trigger,dict) and self.priority_pending_trigger.get('group') is True:
                            self.priority_pending_trigger=None
                    if self.priority_target_change_pending is not None and self.priority_group_run is None:
                        # 先落定当前精确回执，再清理目标作用域历史；未知结果仍留在持久锁中。
                        self.priority_input_sent=False
                        if not self.maintenance_journal.exists():
                            self.priority_run=SingleAttempt()
                            self.apply_priority_target_boundary()
                        return
                    self.priority_input_sent=False
                    self.priority_predispatch_step=None
                    if self.hud_single_shot:
                        self._finish_hud_single_shot()
                        return
                    if (self.predispatch is not None and self.priority_active
                            and self.dispatch_kind=='priority'):
                        if self._promote_predispatch(fields,time.monotonic()):
                            self.priority_retry_at=None
                            return
                    can_continue=False
                    if (self.priority_active and self.dispatch_kind=='priority'
                            and self.saved_run_configuration_matches('priority')
                            and self.protection and self.protection.started):
                        self.priority_run=SingleAttempt(); self.priority_predispatch_step=None
                        can_continue=self.priority_run.arm_priority(self.priority_config[2],self.priority_config[0])
                    if can_continue:
                        self.priority_receipt=ReceiptMatcher(); self.priority_request_id=uuid.uuid4().hex
                        self.priority_receipt_epoch=None; self.priority_receipt_state=None
                        self.priority_retry_at=time.monotonic()+(
                            DISPATCH_FAILURE_RETRY_SECONDS if terminal=='FAILED'
                            else DISPATCH_SUCCESS_REEVALUATION_SECONDS)
                        basis_text=_receipt_basis_text(observed)
                        if terminal=='SUCCEEDED':
                            detail='从第一优先级重新评估；等待至少 50 毫秒并在下一次工作台轮询继续'
                        elif had_group:
                            detail='保留技能组当前步骤；等待至少 150 毫秒并在下一次工作台轮询重新评估'
                        else:
                            detail='不跳过失败条目；等待至少 150 毫秒并在下一次工作台轮询从第一优先级重新评估'
                        self.priority_status.setText('优先级派发：上次尝试'+('成功' if terminal=='SUCCEEDED' else '失败')+
                            '已由'+basis_text+'核实；'+detail)
                    else:
                        self.priority_active=False; self.priority_run.stop()
                        if self.maintenance_lease: self.maintenance_lease.close()
                        self.priority_status.setText('优先级派发：本次尝试'+('成功' if terminal=='SUCCEEDED' else '失败')+
                            '已由'+_receipt_basis_text(observed)+'核实；当前运行意图或工作区状态已结束')
                elif self.priority_receipt.state=='PENDING' or (
                        self.priority_receipt.state=='AMBIGUOUS' and self.priority_group_run is None):
                    self.wait_or_retry_unconfirmed_dispatch(
                        event_state.get('序号') if isinstance(event_state,dict) else None,fields)
                else:
                    self.retry_unconfirmed_dispatch(self.priority_receipt.reason,
                        event_state.get('序号') if isinstance(event_state,dict) else None,allow_review=True)
            else:
                self.wait_or_retry_unconfirmed_dispatch(fields=fields)
            return
        if self.priority_run.phase=='LOCKED' and self.priority_active:
            self.retry_unconfirmed_dispatch('输入器未完成发送或未取得可用回执')
            return
        if self.priority_run.phase!='ARMED': return
        if self._maintenance_layer_blocks_apl():
            self.priority_status.setText('优先级派发：增益维护优先，等待增益维护完成或回执')
            return
        if self.priority_retry_at is not None:
            now=time.monotonic()
            if now<self.priority_retry_at:
                self.priority_status.setText('优先级派发：施法回执已核实；等待重新评估间隔')
                return
            self.priority_retry_at=None
        if not self.saved_run_configuration_matches():
            self.stop_priority('已保存的活动方案变化'); self.priority_status.setText('优先级派发：已保存的活动方案变化，已停止'); return
        if not self.protection or not self.protection.started:
            self.priority_run.stop(); self.priority_status.setText('优先级派发：输入保护未运行'); return
        log=self.priority_audit
        if not log or log.error or log.stopped:
            self.stop_priority('审计日志不可用'); self.priority_status.setText('优先级派发已停止：审计日志不可用'); return
        def audit(decision):
            epoch=self.protection.guard.epoch()
            if type(epoch) is not int: return False
            if not self.priority_receipt.begin(ReceiptAttempt(self.priority_request_id,decision.session,
                    decision.event_baseline,decision.spell_id,time.monotonic())): return False
            journal_sealed=self.maintenance_journal.seal(decision,self.priority_request_id)
            if not journal_sealed: return False
            self.priority_row_index=None if self.priority_group_run is not None else decision.row_index
            if self.priority_group_run is not None:
                self.priority_group_step_index=decision.row_index
            self.priority_receipt_epoch=epoch
            return log.write('priority_attempt_sealed',request_id=self.priority_request_id,spellID=decision.spell_id,
                row_index=decision.row_index,group_index=self.priority_group_index,
                token=decision.token,ap_session=decision.session,ap_tick=decision.tick,observed_at=decision.observed_at,
                control_revision=decision.control_revision,event_baseline=decision.event_baseline,
                manual_epoch=self.priority_receipt_epoch,journal_sealed=journal_sealed)
        def before_send(decision):
            from attack_confirmation import AttackConfirmation
            self.attack_confirmation=AttackConfirmation()
            latest=self._latest_observation()
            if decision.spell_id==6603 and self.priority_group_run is None and isinstance(latest,tuple) and latest[0] in ('VALID','OBSERVING'):
                self.attack_confirmation.arm(self.priority_request_id,latest[2],time.monotonic())
            return persist_before_input_call(self.maintenance_journal,log,self.priority_request_id,
                'priority_input_calling',row_index=decision.row_index,
                group_index=self.priority_group_index,spellID=decision.spell_id)
        def after_input_call(outcome,detail):
            return persist_input_outcome(self.maintenance_journal,log,self.priority_request_id,
                'priority_input_outcome',outcome,detail,row_index=self.priority_row_index,
                group_index=self.priority_group_index,spellID=self.priority_run.attempted_spell_id)
        try:
            now=time.monotonic()
            cast_tail_expected=None
            priority_rows=self.priority_config[2]
            class_token=self.priority_config[0]
            namespace=(class_token,self.priority_config[1],'apl')
            runtime=self.cast_history.state_for_rows(priority_rows,now,class_token)
            runtime['priority_usage_counts']=dict(self.priority_usage_counts)
            runtime['group_consumed']=self.priority_group_consumed
            if self.priority_group_run is None:
                runtime['arcane_stack_window']=self.arcane_stack_window
                runtime['arcane_gate_truth']=True
                selection=preview_priority(priority_rows,fields,now,runtime,
                                            trigger_policy=self.priority_trigger_policy,
                                            observe_triggers=True,trigger_namespace=namespace)
                record_finished_group_previews(selection,self.priority_group_consumed)
                consumed,forced=self._handle_preemption(fields,selection,now)
                if consumed: return
                if forced is None:
                    consumed,forced=self._handle_tail_dispatch(fields,selection,now)
                    if consumed: return
                if forced is not None:
                    priority_rows={1:copy.deepcopy(forced['row'])}
                    cast_tail_expected=forced.get('cast_expected')
                    runtime=self.cast_history.state_for_rows(priority_rows,now,class_token)
                    runtime['priority_usage_counts']=dict(self.priority_usage_counts)
                    runtime['group_consumed']=self.priority_group_consumed
                    # 强制候选（停止宏 followup / 读条尾部 intent）封存后跨 0.75 秒
                    # 复核窗，期间真值层数可能变化；复核必须重新应用真值门槛，
                    # 否则达上限的奥冲会在复核时越限派发，与 HUD 显示分叉。
                    runtime['arcane_stack_window']=self.arcane_stack_window
                    runtime['arcane_gate_truth']=True
                selected=selection.get('candidate')
                if isinstance(selected,dict) and selected.get('trigger') in ('edge','target','combat'):
                    self.priority_pending_trigger={'key':selected.get('trigger_key'),'trigger':selected.get('trigger'),
                                                   'index':selected.get('index'),'group':selected.get('group') is True,
                                                   'epoch':selected.get('trigger_epoch'),
                                                   'target':selected.get('trigger_target')}
                else:
                    self.priority_pending_trigger=None
                if selected and selected.get('group') is True:
                    parent_index=selected['index']
                    group_row=copy.deepcopy(priority_rows[parent_index])
                    group_row['repeatCount']=1
                    # 原版 APL 父策略不继承固定列表的 usagePolicy。
                    group_row['usagePolicy']='always'
                    group_runner=ListLoopRun()
                    if not group_runner.arm({1:group_row}):
                        self.priority_status.setText('优先级技能组无法启动：'+group_runner.reason); return
                    self.priority_group_run=group_runner; self.priority_group_index=parent_index
            if self.priority_group_run is not None:
                group_rows=self.priority_group_run.rows
                group_runtime=self.cast_history.state_for_rows(group_rows,now,class_token)
                group_runtime['priority_usage_counts']=self.priority_group_run.usage_counts()
                adopted_before=self.priority_group_run.adopted_success_count
                failed_before=self.priority_group_run.adopted_failure_count
                group_report=self.priority_group_run.prepare(fields,actions,now,group_runtime)
                adopted_success=self.priority_group_run.adopted_success_count>adopted_before
                adopted_failure=self.priority_group_run.adopted_failure_count>failed_before
                group_status=group_report.get('status')
                if group_status=='CANDIDATE':
                    candidate=group_report['candidate']
                    self.priority_group_step_index=candidate['dispatch_index']
                    self.priority_run=SingleAttempt()
                    if not self.priority_run.arm_sequence(candidate['dispatch_rows'],self.priority_config[0],
                            candidate['dispatch_index'],candidate.get('context_rows',()),
                            candidate.get('target_generation'),candidate.get('event_sequence')):
                        self.stop_priority(self.priority_run.reason)
                        self.priority_status.setText('优先级技能组已停止：'+self.priority_run.reason); return
                    runtime=self.cast_history.state_for_rows(candidate['dispatch_rows'],now,class_token)
                    runtime['priority_usage_counts']=self.priority_group_run.usage_counts()
                elif group_status in ('COMPLETED','NO_CANDIDATE'):
                    terminal=self.priority_group_run.last_group_terminal
                    terminal_finished=(isinstance(terminal,dict) and terminal.get('finished') is True
                        and terminal.get('parent_index')==1)
                    terminal_completed=terminal_finished and terminal.get('completed') is True
                    if terminal_finished and type(self.priority_group_index) is int:
                        group_index=self.priority_group_index
                        self.priority_group_consumed.add(group_index)
                        pending=self.priority_pending_trigger
                        if (terminal_completed and isinstance(pending,dict)
                                and pending.get('group') is True and pending.get('index')==group_index):
                            if not self.priority_trigger_policy.succeeded(pending.get('key'),pending.get('trigger'),
                                    epoch=pending.get('epoch'),target=pending.get('target')):
                                self.stop_priority('技能组完成后无法安全记录优先级触发额度')
                                self.priority_status.setText('优先级技能组已锁定：触发额度无法安全保存')
                                return
                            if log: log.write('priority_trigger_consumed',index=pending.get('index'),
                                trigger=pending.get('trigger'),source='completed_group')
                            self.priority_pending_trigger=None
                    if log:
                        log.write('priority_group_finished',group_index=self.priority_group_index,
                            completed_groups=self.priority_group_run.completed_groups,
                            reason=group_report.get('reason'))
                    self.priority_group_run=None; self.priority_group_index=None; self.priority_group_step_index=None
                    if isinstance(self.priority_pending_trigger,dict) and self.priority_pending_trigger.get('group') is True:
                        self.priority_pending_trigger=None
                    if self.priority_target_change_pending is not None:
                        self.priority_run=SingleAttempt()
                        self.apply_priority_target_boundary()
                        return
                    self.priority_run=SingleAttempt()
                    if not self.priority_run.arm_priority(priority_rows,self.priority_config[0]):
                        self.stop_priority(self.priority_run.reason); return
                    runtime=self.cast_history.state_for_rows(priority_rows,now,class_token)
                    runtime['priority_usage_counts']=dict(self.priority_usage_counts)
                    runtime['group_consumed']=self.priority_group_consumed
                    # 技能组完成后回落到普通 APL：此处 arm_priority 走 preview_priority，
                    # 与 HUD 显示统一应用真值门槛，避免回落首跳绕过奥冲上限。
                    runtime['arcane_stack_window']=self.arcane_stack_window
                    runtime['arcane_gate_truth']=True
                elif group_status=='STOPPED':
                    self.stop_priority(group_report.get('reason','技能组已停止'))
                    self.priority_status.setText('优先级技能组已停止：'+group_report.get('reason','状态机停止')); return
                elif group_status=='REVIEW_REQUIRED':
                    self.priority_group_run.require_session_review(fields)
                    self.pause_priority(group_report.get('reason','AP 会话变化；技能组目标上下文待人工核查'))
                    self.priority_status.setText('优先级技能组已暂停：'+group_report.get('reason','目标上下文待人工核查'))
                    return
                else:
                    reason=group_report.get('reason','技能组状态未知')
                    if adopted_success or adopted_failure:
                        self.priority_retry_at=time.monotonic()+(
                            DISPATCH_FAILURE_RETRY_SECONDS if adopted_failure
                            else DISPATCH_SUCCESS_REEVALUATION_SECONDS)
                        self.priority_status.setText('优先级技能组：'+
                            ('沿用的当前施法已成功' if adopted_success else '沿用的当前施法失败或被打断')+
                            ('；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success
                             else '；等待至少 150 毫秒及下一次工作台轮询后重新评估当前步骤'))
                        return
                    self.priority_status.setText('优先级技能组：'+reason)
                    block=('group',group_status,reason,self.priority_group_index)
                    if block!=self.priority_last_block:
                        log.write('priority_group_waiting',group_index=self.priority_group_index,
                            status=group_status,reason=reason)
                        self.priority_last_block=block
                    return
                if adopted_success or adopted_failure:
                    self.priority_retry_at=time.monotonic()+(
                        DISPATCH_FAILURE_RETRY_SECONDS if adopted_failure
                        else DISPATCH_SUCCESS_REEVALUATION_SECONDS)
                    self.priority_status.setText('优先级技能组：'+
                        ('沿用的当前施法已成功；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success
                         else '沿用的当前施法失败或被打断；等待至少 150 毫秒及下一次工作台轮询后重评当前步骤'))
                    return
            result,reason=attempt_once(self.priority_run,fields,actions,time.monotonic(),self.protection,self._latest_observation,time.monotonic,audit,runtime_state=runtime,before_send=before_send,after_input_call=after_input_call,
                                       trigger_policy=self.priority_trigger_policy if self.dispatch_kind=='priority' else None,
                                       trigger_namespace=(self.priority_config[0],self.priority_config[1],'apl')
                                       if self.dispatch_kind=='priority' and self.priority_config else None,
                                       cast_expected=cast_tail_expected,outside_combat_allowed=self._hud_pull_window_open)
        except Exception as exc:
            if self.priority_run.attempted and not self.priority_run.external_call_started:
                if not settle_not_called_attempt(self.priority_run,self.maintenance_journal,
                        self.priority_request_id,'优先级执行期间异常，但当前调用栈确认输入器未调用'):
                    self.priority_status.setText('优先级派发已锁定：未调用记录无法安全结清；输入器未调用')
            self.pause_priority('内部异常')
            log.write('priority_error',error=type(exc).__name__,
                input_call_started=self.priority_run.external_call_started,
                input_outcome=self.priority_run.input_outcome)
            self.priority_status.setText('优先级派发已暂停：内部异常 '+type(exc).__name__+
                ('；输入器未调用' if not self.priority_run.external_call_started else '；输入结果需核查'))
            return
        detail=self.priority_run.diagnostic
        self.priority_status.setText('优先级派发：'+reason+('；'+detail['category']+'：'+detail['detail'] if detail else ''))
        block=(reason,repr(detail))
        if result is None and block!=self.priority_last_block:
            log.write('priority_waiting',reason=reason,diagnostic=detail); self.priority_last_block=block
        if result is not None:
            self.priority_input_sent=result is True
            if not self.priority_run.external_call_started and not settle_not_called_attempt(
                    self.priority_run,self.maintenance_journal,self.priority_request_id,reason):
                self.retry_unconfirmed_dispatch('输入器未调用，但持久记录无法安全结清')
                return
            if self.priority_run.persistence_failure:
                self.pause_priority('输入或审计状态持久记录失败')
                self.priority_status.setText('优先级派发已暂停：记录写入失败；输入阶段 '+self.priority_run.input_outcome+
                    ('；游戏结果等待公开回执' if self.priority_input_sent else '；本次输入器未调用'))
                return
            if not log.write('priority_attempt',request_id=self.priority_request_id,
                    spellID=self.priority_run.attempted_spell_id,input_sent=result,reason=reason,
                    input_call_started=self.priority_run.external_call_started,
                    interface_outcome=self.priority_run.input_outcome,
                    interface_result_persisted=self.priority_run.input_outcome_persisted,
                    receipt='WAITING_PUBLIC_EVENT' if result else 'NOT_CONFIRMED',diagnostic=detail):
                self.pause_priority('派发结果审计日志写入失败')
                self.priority_status.setText('优先级派发已暂停：结果日志写入失败；未决输入保留核查锁')
                return
            if self.priority_run.external_call_started and result is False:
                self.retry_unconfirmed_dispatch(self.priority_run.input_outcome)
    def tick_sequence(self,fields,actions):
        if self.dispatch_kind!='sequence': return
        if self.priority_active and self.priority_config and self.current_class is None:
            self.sequence_status.setText('列表循环：实时职业身份未知；保留进度并等待有效公开身份')
            return
        if self.priority_active and self.priority_config and self.current_class!=self.priority_config[0]:
            self.stop_priority('已确认的实时职业变化'); return
        if self.priority_active:
            observed_at=time.monotonic()
            class_token=self.priority_config[0] if self.priority_config else None
            runtime=self.cast_history.state_for_rows(self.sequence_run.rows or {},observed_at,class_token)
            self.sequence_run.observe_edges(fields,observed_at,runtime)
        if self.priority_run.phase=='LOCKED' and self.priority_input_sent:
            event_state=fields.get('施法事件观察') if isinstance(fields,dict) else None
            frame=fields.get('采集帧身份') if isinstance(fields,dict) else None
            epoch=(self.protection.guard.epoch() if self.protection and self.protection.guard else None)
            manual_clear=type(epoch) is int and epoch==self.priority_receipt_epoch
            identity=frame.get('session') if isinstance(frame,dict) else None
            if isinstance(event_state,dict) and isinstance(identity,int):
                result=self.priority_receipt.observe(identity,event_state.get('事件',()),True,(manual_clear if self.app_settings.get('diagnostic_manual_receipt_guard',False) else True),
                    event_state.get('身份版本'),event_state.get('序号'),
                    unstarted_terminal_allowed=manual_clear,observed_at=time.monotonic())
                new_state=(self.priority_receipt.state,self.priority_receipt.reason)
                if new_state!=self.priority_receipt_state:
                    if not persist_receipt_state(self.priority_audit,'list_receipt_state',
                        request_id=self.priority_request_id,
                        state=new_state[0],reason=new_state[1],event_sequence=event_state.get('序号'),
                        matches=result,manual_input_unchanged=manual_clear,
                        **self.priority_receipt.diagnostic_fields()):
                        self.retry_unconfirmed_dispatch('列表回执状态日志写入失败；持久尝试保留待核查',
                            event_state.get('序号'))
                        return
                    self.priority_receipt_state=new_state
                interpretation=interpret_observation(result,self.priority_receipt)
                if interpretation.terminal:
                    self.priority_owned_cast=None
                    observed=interpretation.observed
                    terminal=interpretation.terminal
                    if not persist_receipt_resolution(self.maintenance_journal,self.priority_audit,
                            self.priority_request_id,terminal,observed,'list_attempt_resolved',
                            index=self.priority_row_index):
                        self.retry_unconfirmed_dispatch('列表精确回执已观察，但终态日志或持久记录结清失败；待人工核查',
                            event_state.get('序号'))
                        return
                    self.issue_collector.mark_resolved(self.priority_request_id)
                    if terminal=='SUCCEEDED' and not self.sequence_run.succeeded(self.priority_row_index):
                        self.priority_active=False
                        self.priority_audit.write('list_progress_error',reason=self.sequence_run.reason)
                        self.sequence_status.setText('列表循环已锁定：'+self.sequence_run.reason)
                        return
                    if terminal=='SUCCEEDED' and self.priority_config:
                        self.cast_history.mark_strategy_success(self.priority_config[0],observed.get('spellID'))
                    self.priority_input_sent=False
                    if self.sequence_run.phase=='COMPLETED':
                        self.priority_active=False; self.priority_run.stop()
                        if self.maintenance_lease: self.maintenance_lease.close()
                        self.sequence_status.setText('列表循环：'+self.sequence_run.reason)
                        return
                    if (not self.saved_run_configuration_matches('list')
                            or not self.protection or not self.protection.started):
                        self.stop_priority('运行配置或输入保护状态变化')
                        self.sequence_status.setText('列表循环：本次尝试结果已核实；运行配置或保护状态变化，已停止')
                        return
                    self.priority_run=SingleAttempt(); self.priority_receipt=ReceiptMatcher()
                    self.priority_request_id=uuid.uuid4().hex; self.priority_receipt_epoch=None
                    self.priority_receipt_state=None; self.priority_retry_at=time.monotonic()+(
                        DISPATCH_SUCCESS_REEVALUATION_SECONDS if terminal=='SUCCEEDED'
                        else DISPATCH_FAILURE_RETRY_SECONDS)
                    self.sequence_status.setText('列表循环：上次施法'+('成功' if terminal=='SUCCEEDED' else '失败')+
                        '已由'+_receipt_basis_text(observed)+'核实；'+
                        ('推进到下一步；等待至少 50 毫秒及下一次工作台轮询后继续' if terminal=='SUCCEEDED'
                         else '保留当前步骤；等待至少 150 毫秒及下一次工作台轮询后重试'))
                elif self.priority_receipt.state=='PENDING':
                    self.wait_or_retry_unconfirmed_dispatch(
                        event_state.get('序号') if isinstance(event_state,dict) else None,fields)
                else:
                    self.retry_unconfirmed_dispatch(self.priority_receipt.reason,
                        event_state.get('序号') if isinstance(event_state,dict) else None,allow_review=True)
            else:
                self.wait_or_retry_unconfirmed_dispatch(fields=fields)
            return
        if not self.priority_active: return
        if self.priority_run.phase=='LOCKED':
            self.retry_unconfirmed_dispatch('输入器未完成发送或未取得可用回执')
            return
        if self._maintenance_layer_blocks_apl():
            self.sequence_status.setText('列表循环：增益维护优先，等待增益维护完成或回执')
            return
        if self.priority_retry_at is not None:
            now=time.monotonic()
            if now<self.priority_retry_at:
                self.sequence_status.setText('列表循环：施法回执已核实；等待重新评估间隔')
                return
            self.priority_retry_at=None
        if not self.saved_run_configuration_matches('list'):
            self.stop_priority('已保存的列表循环活动方案变化')
            self.sequence_status.setText('列表循环：已保存的活动方案变化，已停止'); return
        if not self.protection or not self.protection.started:
            self.stop_priority('输入保护未运行'); self.sequence_status.setText('列表循环：输入保护未运行，已停止'); return
        log=self.priority_audit
        if not log or log.error or log.stopped:
            self.stop_priority('审计日志不可用'); self.sequence_status.setText('列表循环已停止：审计日志不可用'); return
        class_token=self.priority_config[0] if self.priority_config else None
        now=time.monotonic(); runtime=self.cast_history.state_for_rows(self.sequence_run.rows,now,class_token)
        runtime['priority_usage_counts']=self.sequence_run.usage_counts()
        if self.priority_run.phase!='ARMED':
            adopted_success_before=self.sequence_run.adopted_success_count
            adopted_failure_before=self.sequence_run.adopted_failure_count
            report=self.sequence_run.prepare(fields,actions,now,runtime)
            adopted_success=self.sequence_run.adopted_success_count>adopted_success_before
            adopted_failure=self.sequence_run.adopted_failure_count>adopted_failure_before
            if report['status']=='STOPPED':
                self.stop_priority(report['reason']); self.sequence_status.setText('列表循环已停止：'+report['reason']); return
            if report['status']=='REVIEW_REQUIRED':
                self.pause_priority(report['reason'])
                self.sequence_status.setText('列表循环已暂停：'+report['reason']+'；核查后可继续当前进度')
                return
            if report['status']=='COMPLETED':
                self.priority_active=False
                if self.maintenance_lease: self.maintenance_lease.close()
                self.sequence_status.setText('列表循环：'+report['reason']); return
            if report['status']!='CANDIDATE':
                if adopted_success or adopted_failure:
                    self.priority_retry_at=time.monotonic()+(DISPATCH_SUCCESS_REEVALUATION_SECONDS
                        if adopted_success else DISPATCH_FAILURE_RETRY_SECONDS)
                    self.sequence_status.setText('列表循环：'+('沿用的当前施法已成功' if adopted_success else '沿用的当前施法失败或被打断')+
                        ('；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success
                         else '；等待至少 150 毫秒及下一次工作台轮询后重试当前步骤'))
                    return
                self.sequence_status.setText('列表循环：'+report['reason'])
                block=(report['status'],report['reason'],self.sequence_run.index)
                if block!=self.sequence_last_block:
                    log.write('list_waiting',status=report['status'],reason=report['reason'],index=self.sequence_run.index)
                    self.sequence_last_block=block
                return
            if adopted_success or adopted_failure:
                self.priority_retry_at=time.monotonic()+(DISPATCH_SUCCESS_REEVALUATION_SECONDS
                    if adopted_success else DISPATCH_FAILURE_RETRY_SECONDS)
                self.sequence_status.setText('列表循环：'+('沿用的当前施法已成功' if adopted_success else '沿用的当前施法失败或被打断')+
                    ('；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success
                     else '；等待至少 150 毫秒及下一次工作台轮询后重试当前步骤'))
                return
            self.sequence_last_block=None
            self.priority_run=SingleAttempt()
            candidate=report['candidate']
            if not self.priority_run.arm_sequence(candidate.get('dispatch_rows',self.sequence_run.rows),class_token,
                    candidate.get('dispatch_index',candidate['index']),candidate.get('context_rows',()),
                    candidate.get('target_generation'),candidate.get('event_sequence')):
                self.stop_priority(self.priority_run.reason); self.sequence_status.setText('列表循环已停止：'+self.priority_run.reason); return
        def audit(decision):
            epoch=self.protection.guard.epoch()
            if type(epoch) is not int: return False
            if not self.priority_receipt.begin(ReceiptAttempt(self.priority_request_id,decision.session,
                    decision.event_baseline,decision.spell_id,time.monotonic())): return False
            if not self.maintenance_journal.seal(decision,self.priority_request_id): return False
            self.priority_row_index=decision.row_index
            self.priority_receipt_epoch=epoch
            return log.write('list_attempt_sealed',request_id=self.priority_request_id,index=decision.row_index,
                spellID=decision.spell_id,token=decision.token,ap_session=decision.session,ap_tick=decision.tick,
                observed_at=decision.observed_at,control_revision=decision.control_revision,
                event_baseline=decision.event_baseline,manual_epoch=self.priority_receipt_epoch)
        def before_send(decision):
            return persist_before_input_call(self.maintenance_journal,log,self.priority_request_id,
                'list_input_calling',index=decision.row_index,spellID=decision.spell_id)
        def after_input_call(outcome,detail):
            return persist_input_outcome(self.maintenance_journal,log,self.priority_request_id,
                'list_input_outcome',outcome,detail,index=self.priority_row_index,
                spellID=self.priority_run.attempted_spell_id)
        try:
            result,reason=attempt_once(self.priority_run,fields,actions,time.monotonic(),self.protection,
                self._latest_observation,time.monotonic,audit,
                runtime_state=runtime,before_send=before_send,after_input_call=after_input_call,
                outside_combat_allowed=self._hud_pull_window_open)
        except Exception as exc:
            if self.priority_run.attempted and not self.priority_run.external_call_started:
                if not settle_not_called_attempt(self.priority_run,self.maintenance_journal,
                        self.priority_request_id,'列表循环期间异常，但当前调用栈确认输入器未调用'):
                    self.sequence_status.setText('列表循环已锁定：未调用记录无法安全结清；输入器未调用')
            self.pause_priority('内部异常')
            log.write('list_error',error=type(exc).__name__,
                input_call_started=self.priority_run.external_call_started,
                input_outcome=self.priority_run.input_outcome)
            self.sequence_status.setText('列表循环已暂停：内部异常 '+type(exc).__name__+
                ('；输入器未调用' if not self.priority_run.external_call_started else '；输入结果需核查'))
            return
        detail=self.priority_run.diagnostic
        self.sequence_status.setText('列表循环：步骤 '+str(self.sequence_run.index)+' · '+reason+
            ('；'+detail['category']+'：'+detail['detail'] if detail else ''))
        block=(reason,repr(detail))
        if result is None and block!=self.sequence_last_block:
            log.write('list_waiting',index=self.sequence_run.index,reason=reason,diagnostic=detail)
            self.sequence_last_block=block
        if result is not None:
            self.priority_input_sent=result is True
            if not self.priority_run.external_call_started and not settle_not_called_attempt(
                    self.priority_run,self.maintenance_journal,self.priority_request_id,reason):
                self.retry_unconfirmed_dispatch('列表循环输入器未调用，但持久记录无法安全结清')
                return
            if self.priority_run.persistence_failure:
                self.pause_priority('输入或审计状态持久记录失败')
                self.sequence_status.setText('列表循环已暂停：记录写入失败；输入阶段 '+self.priority_run.input_outcome+
                    ('；游戏结果等待公开回执' if self.priority_input_sent else '；本次输入器未调用'))
                return
            if not log.write('list_attempt',request_id=self.priority_request_id,
                    index=self.priority_row_index,spellID=self.priority_run.attempted_spell_id,input_sent=result,
                    reason=reason,input_call_started=self.priority_run.external_call_started,
                    interface_outcome=self.priority_run.input_outcome,
                    interface_result_persisted=self.priority_run.input_outcome_persisted,
                    receipt='WAITING_PUBLIC_EVENT' if result else 'NOT_CONFIRMED',diagnostic=detail):
                self.pause_priority('派发结果审计日志写入失败')
                self.sequence_status.setText('列表循环已暂停：结果日志写入失败；未决输入保留核查锁')
                return
            if self.priority_run.external_call_started and result is False:
                self.retry_unconfirmed_dispatch(self.priority_run.input_outcome)
    def update_maintenance_diagnostic(self,class_token,fields):
        config=((self.workspace.data.get('maintenance') or {}).get(class_token)
                if class_token and isinstance(self.workspace.data,dict) else None)
        now=time.monotonic()
        rows=config.get('rows') if isinstance(config,dict) else None
        runtime=self.cast_history.state_for_rows(rows,now,class_token) if isinstance(rows,dict) else {}
        report=trace_maintenance(config,class_token,fields,now,runtime_state=runtime)
        lines=['增益维护逐项只读诊断：'+report['reason']]
        control=fields.get('游戏派发控制') if isinstance(fields,dict) else None
        if isinstance(control,dict) and control.get('quality')=='VALID':
            lines.append('游戏端控制：模式 %s · 许可%s · AP信号%s · 意图%s · 门禁%s · 修订%s' % (
                control.get('mode'), '开' if control.get('permission') else '关',
                '开' if control.get('signal') else '关', '开' if control.get('intent') else '关',
                control.get('gate'), control.get('revision')))
            if control.get('mode')=='semi':
                lines[-1]+=' · 半自动键 '+str(control.get('semi_key') or '未设置')
        elif isinstance(control,dict):
            lines.append('游戏端控制：%s · %s' % (control.get('quality','UNKNOWN'),control.get('reason','原因未知')))
        else:
            lines.append('游戏端控制：未接收')
        if report.get('actions_count') is not None:
            lines.append('当前动作目录：%s 项；状态：%s' % (report['actions_count'],report['status']))
        priority=report.get('priority') if isinstance(report,dict) else None
        if isinstance(priority,dict):
            if priority.get('status')=='CANDIDATE':
                lines.append('增益优先级推荐：条目 %s · 技能 ID %s · %s' % (
                    priority.get('index'),priority.get('spellID'),priority.get('reason')))
            else:
                lines.append('增益优先级状态：%s · %s' % (priority.get('status'),priority.get('reason')))
        for row in report.get('rows',[]):
            skill='ID '+str(row.get('spellID') or '未知')
            binding='；按键 '+row['binding'] if row.get('binding') else ''
            strategy='策略满足' if row.get('strategy_result') is True else '策略不满足' if row.get('strategy_result') is False else '策略未知'
            lines.append('%s · %s · %s · %s：%s%s' % (row.get('index','?'),skill,strategy,row.get('status','UNKNOWN'),row.get('reason','原因未知'),binding))
        lines.append('此诊断仅说明公开证据与首个阻断原因，不代表输入保护通过或派发成功。')
        text='\n'.join(lines)
        if self.maintenance_diagnostic.toPlainText()!=text:
            self.maintenance_diagnostic.setPlainText(text)
    def _configured_internal_cooldown_spell_ids(self,class_token):
        """仅跟踪原版 UsesInternalCooldown 会观察的当前职业技能。"""
        saved=self.workspace.saved
        if not isinstance(saved,dict) or not isinstance(class_token,str): return set()
        # saved 快照只在载入／显式保存时替换；按快照和职业缓存，避免每个 AP 采样帧重扫配置。
        if saved is not self._internal_cd_watchlist_source:
            self._internal_cd_watchlist_source=saved
            self._internal_cd_watchlist_cache={}
        cached=self._internal_cd_watchlist_cache.get(class_token)
        if cached is not None: return set(cached)
        tracked=set()
        def values(table): return list(table.values()) if isinstance(table,dict) else []
        def visit(rows):
            for row in values(rows):
                if not isinstance(row,dict) or row.get('invalid'): continue
                strategies=row.get('strategies')
                uses_cd=False
                for strategy in values(strategies):
                    conditions=strategy.get('conditions') if isinstance(strategy,dict) else None
                    if any(isinstance(condition,dict) and condition.get('kind')=='internalCooldown'
                           and type(condition.get('threshold')) in (int,float)
                           and 0<condition.get('threshold')<=86400
                           for condition in values(conditions)):
                        uses_cd=True; break
                sid=row.get('spellID')
                if uses_cd and row.get('kind')!='item' and type(sid) is int and sid>0: tracked.add(sid)
                group=row.get('group')
                if isinstance(group,dict): visit(group.get('steps'))
        profiles=saved.get('classProfiles')
        if isinstance(profiles,dict):
            for class_ref,scenes in profiles.items():
                if isinstance(class_ref,str) and class_ref.split(':',1)[0]==class_token:
                    for rows in values(scenes): visit(rows)
        apl=saved.get('apl'); custom=apl.get('custom') if isinstance(apl,dict) else None
        plans=custom.get(class_token) if isinstance(custom,dict) else None
        if isinstance(plans,dict):
            for rows in values(plans): visit(rows)
        maintenance=saved.get('maintenance')
        configured=maintenance.get(class_token) if isinstance(maintenance,dict) else None
        if isinstance(configured,dict): visit(configured.get('rows'))
        self._internal_cd_watchlist_cache[class_token]=frozenset(tracked)
        return tracked
    def _set_compact_status(self,label,brief,full,limit):
        """单行状态胶囊：显示精简文案，超宽省略，完整信息保留在 tooltip。"""
        label.setToolTip(full)
        shown=self.fontMetrics().elidedText(brief,Qt.TextElideMode.ElideRight,limit)
        if shown!=label.text(): label.setText(shown)

    @staticmethod
    def _brief_state_text(text):
        """观察状态精简：状态码 + 首段原因，身份等长明细留在 tooltip。"""
        parts=[p.strip() for p in str(text).split(' · ') if p.strip()]
        brief=parts[0] if parts else '等待'
        if len(parts)>1:
            reason=parts[1].split('；')[0].strip()
            if (reason and reason not in brief
                    and not reason.startswith(('角色身份','实时职业','历史职业','浏览','草稿'))):
                brief+=' · '+reason
        return brief

    def _set_state_text(self,text):
        """状态文本脏检查：内容不变不重复 setText/setToolTip，避免每帧无谓重绘。"""
        if text==getattr(self,'_last_state_text',None):return
        self._last_state_text=text
        self._set_compact_status(self.state,self._brief_state_text(text),text,300)

    def _update_observation_issue(self,status,reason):
        """观察失效分层记账：等待／短暂失效不入库；持续失效与堆栈故障才记 WARNING/ERROR。

        连续计时只在失效持续期间累积，恢复有效帧即清零；reason 归一剥离动态秒数，
        使同一次失效合并为一条，不再因秒数不同被拆成多条问题。
        """
        reason=str(reason or '')
        degraded=status in ('STALE','INVALID')
        if not degraded:
            self._observation_degraded_since=None; elapsed=0.0
        else:
            now=time.monotonic()
            if self._observation_degraded_since is None:self._observation_degraded_since=now
            elapsed=now-self._observation_degraded_since
        has_stack='Traceback' in reason or '堆栈' in reason
        state_class=classify_observation_state(status,reason,elapsed=elapsed,has_stack=has_stack)
        self._observation_state_class=state_class
        if not observation_ingestable(state_class):
            # 恢复有效帧或回到等待态：清掉去重标记，下一次持续失效作为新一次记录。
            self._last_issue_observation=None
            return
        normalized=normalize_observation_reason(reason)
        issue_key=(state_class,normalized)
        if issue_key==getattr(self,'_last_issue_observation',None):return
        self.issue_collector.ingest({'event':'observation_invalid','observation_state_class':state_class,
            'reason':normalized,'observation_status':status},self.issue_context())
        self._last_issue_observation=issue_key

    def poll(self):
        started=time.perf_counter()
        try: return self._poll_once()
        finally: self.performance.record('TEK状态轮询更新毫秒',(time.perf_counter()-started)*1000)
    def _tick_performance_and_name_catalog(self):
        self.performance.sample_process()
        if self._spell_name_dirty and get_spell_name_catalog().save():
            self._spell_name_dirty=False
    def _poll_once(self):
        # 一帧只读一次待核查账本状态，供本帧各消费点复用，避免重复 exists()/snapshot()。
        # “全部自动继续”口径：非运行态的残留未知输入先独立留证、释放全局锁，
        # 再取本帧账本状态，避免下次启动被“待人工核查”永久挡住。
        if self._auto_defer_stale_pending():
            pass
        journal_pending=self.maintenance_journal.exists()
        if not self.observer or self.observer.stop_event.is_set():
            self.sync_dispatch_toggle(journal_pending); return
        try: status,reason,fields=self.observer.events.get_nowait()
        except queue.Empty: self.sync_dispatch_toggle(journal_pending); return
        # 观察失效分层：正常等待／短暂失效只更新状态，连续失效超时或带堆栈才记问题。
        self._update_observation_issue(status,reason)
        self.observation_status=status; self.observation_reason=reason
        # 单帧只装饰并赋值一次；后续诊断、施法历史与派发共用同一份字段。
        if status in ('VALID','OBSERVING') and isinstance(fields,dict):
            fields=self._decorate_observation((status,reason,fields))[2]
            self.latest_fields=fields
            # 累积 spellID→技能名历史目录：旧等级ID离开动作栏后仍可反查，供运行时解析与手动校准使用。
            if get_spell_name_catalog().observe_fields(fields):
                self._spell_name_dirty=True
            self._startup_workspace_sync(fields)
        else:
            self.latest_fields=None
        if status not in ('VALID','OBSERVING') and self.priority_active:
            pending=journal_pending or self.priority_run.attempted
            waiting=('；未决输入仍保留待核查锁' if pending else '；运行历史未重置')
            if self.dispatch_kind=='sequence':
                self.sequence_status.setText('列表循环：观察暂不可用，运行意图保留'+waiting+'；恢复后重新校验')
            else:
                self.priority_status.setText('优先级派发：观察暂不可用，运行意图保留'+waiting+'；恢复后重新校验')
        control=fields.get('游戏派发控制') if isinstance(fields,dict) else None
        # 半自动键只由本机模式决定；游戏端 semi_key 仅在切到 semi 模式时作为一次性默认值。
        self._apply_semi_key()
        # 本机自动启动模式：进战斗开始、脱战暂停；游戏端门禁已固定常开。
        if status in ('VALID','OBSERVING'):
            self._drive_hud_gate_round(fields)
            self._drive_hud_standby(fields,journal_pending)
            self._drive_auto_mode(fields,journal_pending)
        if isinstance(control,dict):
            control_hint=(' · 游戏控制 '+control.get('mode','未知')+'／意图'+('开' if control.get('intent') else '关')+
                          '／门禁'+str(control.get('gate','未知'))+
                          ('／半自动键'+str(control.get('semi_key') or '未设置') if control.get('mode')=='semi' else '')
                          if control.get('quality')=='VALID' else ' · 游戏控制 '+control.get('reason','未知'))
        else: control_hint=''
        if isinstance(control,dict) and control.get('quality')=='VALID': control_hint+='（门禁旁路）'
        token=public_class(status,fields)
        frame_identity=fields.get('采集帧身份') if isinstance(fields,dict) else None
        catalog_session=(frame_identity.get('session'),token) if isinstance(frame_identity,dict) and token else None
        if catalog_session and catalog_session!=getattr(self,'_spellbook_reload_session',None):
            self._spellbook_reload_session=catalog_session
            if self.game_root: self.assets.load_probe_data()
        if self.latest_fields is not None:
            tracked=self._configured_internal_cooldown_spell_ids(token) if token else set()
            self.cast_history.observe(self.latest_fields,time.monotonic(),tracked)
        previous_live=self.current_class
        if token:
            self.current_class=token; self.historical_class=token
        else:
            if previous_live: self.historical_class=previous_live
            self.current_class=None
        if self.browse=='自动' and token!=previous_live: self.refresh_plans(preserve=False)
        self._set_state_text(status+' · '+reason+control_hint+self._identity_summary())
        self.update_maintenance_diagnostic(token, fields if status=='OBSERVING' else None)
        if self.protection and self.protection.started:
            identity=fields.get('采集帧身份') if status in ('VALID','OBSERVING') and isinstance(fields,dict) else None
            if isinstance(identity,dict): self.protection.observe_frame(identity.get('session'),identity.get('tick'),True,observed_at=identity.get('observed_at'),source_bounds=identity.get('bounds'))
            else: self.protection.observe_frame(None,None,False)
            _,protection_reason=self.protection.preflight('F1'); self.protection_label.setText('半自动输入监控（F1 示例）：'+protection_reason)
        # 【临时探针·验证后删除】读取四格层数信号并只在变化时落日志；不影响派发。
        from .arcane_stack_probe import describe as describe_arcane_probe
        probe_sample=self.arcane_stack_probe.observe(self.latest_fields,time.monotonic())
        # 每帧更新奥冲 18 秒窗口；会话切换/18 秒到期/四格真值均由窗口内部处理。
        self.arcane_stack_window.observe(self.latest_fields)
        probe_text=describe_arcane_probe(probe_sample)
        if self.arcane_stack_probe_label.text()!=probe_text: self.arcane_stack_probe_label.setText(probe_text)
        if self.diag.isVisible():
            data={k:v for k,v in (fields or {}).items() if k not in ('动作目录','技能属性目录')} if isinstance(fields,dict) else {}
            text='状态：'+status+'\n'+reason+'\n动作数量：'+str(len(fields.get('动作目录',[])) if isinstance(fields,dict) else '未知')+'\n'+str(data)
            if self.diag_text.toPlainText()!=text: self.diag_text.setPlainText(text)
        actions=fields.get('动作目录',[]) if status in ('VALID','OBSERVING') and isinstance(fields,dict) else []
        signature=tuple((a.get('kind'),a.get('id'),a.get('name'),a.get('key')) for a in actions if isinstance(a,dict))
        if signature!=self.action_signature:
            keys_before=tuple((a.get('id'),a.get('key')) for a in self.actions if isinstance(a,dict))
            keys_after=tuple((a.get('id'),a.get('key')) for a in actions if isinstance(a,dict))
            self.actions=actions; self.action_signature=signature; self.refresh_library()
            # 动作目录晚于方案列表到达时，方案行只刷新了技能库不会重绘键位列；
            # 键位/身份真正变化时补一次当前方案行刷新，避免重启后整列显示“—”。
            if keys_before!=keys_after and self.selected: self.refresh_rows(preserve=True)
        else:
            self.actions=actions
        if status in ('VALID','OBSERVING') and isinstance(fields,dict):
            self.tick_maintenance(fields,actions); self.tick_priority(fields,actions); self.tick_sequence(fields,actions)
        _,row=self.selected_row()
        if row: self.update_strategy_preview(row)
        self.sync_dispatch_toggle(journal_exists=journal_pending)
    def request_exit(self):
        self._exit_requested=True
        accepted=self.close()
        if not accepted:self._exit_requested=False;return False
        app=QApplication.instance()
        if self.tray_controller and app:app.quit()
        return True
    def closeEvent(self,event):
        if self.tray_controller is not None and not self._exit_requested:
            # 默认留在任务栏，不缩进托盘隐藏区；退出仍走“文件 → 退出Tactic Echo Console”。
            self.showMinimized()
            self.statusBar().showMessage('工作台已最小化到任务栏；退出请使用 文件 → 退出Tactic Echo Console。',8000)
            event.ignore();return
        if not self.guard(): event.ignore(); return
        if self.maintenance_active: self.stop_maintenance('工作台关闭')
        if self.maintenance_layer_active or self.maintenance_layer_attempt: self._stop_maintenance_layer('工作台关闭')
        if self.priority_active or self.priority_run.phase=='ARMED': self.stop_priority('工作台关闭')
        if self.protection:
            ok,reason=self.protection.stop()
            if not ok: QMessageBox.warning(self,'输入保护尚未停止',reason); event.ignore(); return
        if self.maintenance_lease: self.maintenance_lease.close()
        if not self.assets.close():
            if self.resource_progress:
                self.resource_progress.hide(); self.resource_progress.deleteLater(); self.resource_progress=None
            self.statusBar().showMessage('资源任务仍在运行，请稍后关闭。',5000); event.ignore(); return
        self.timer.stop()
        self.hud_visibility_timer.stop()
        self.performance_timer.stop(); self.performance.sample_process()
        self.icon_timer.stop()
        self.issue_timer.stop()  # 问题计数定时器随窗口关闭一并停止，避免关闭后回调污染后续实例
        if self._spell_name_dirty:
            get_spell_name_catalog().save(); self._spell_name_dirty=False
        if self.observer:
            self.observer.stop()
            if self.observer.thread: self.observer.thread.join(timeout=1)
        try: self.performance.save()
        except (OSError,ValueError,TypeError): pass
        self.hud_controller.save()
        self.settings.setValue('hud/mode',self.hud.display_mode); self.settings.setValue('hud/position',self.hud.pos()); self.settings.setValue('hud/mini',self.hud.mini); self.settings.setValue('hud/locked',self.hud.locked); self.settings.setValue('hud/scale',self.hud.scale); self.hud.close()
        self.settings.setValue('window/geometry',self.saveGeometry()); self.settings.setValue('window/splitter',self.split.saveState()); self.settings.sync()
        if self.tray_controller:self.tray_controller.close()
        super().closeEvent(event)
