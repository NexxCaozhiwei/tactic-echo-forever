# 停止、锁定、暂停与等待路径索引

生成日期：2026-12-09。以下为当前源码的调用、状态赋值、模型返回及界面提示索引，共388项。包含用户主动停止和正常等待，不能将每一行视为程序故障。动态表达式需结合所在函数分支检查；静态索引不代表已实机覆盖所有分支。审计结论见[异常分类专项](ISSUE_COLLECTION_AUDIT_2026-12-09.md)。

| 文件 | 函数 | 行号 | 节点 | 实际表达式 |
| --- | --- | --- | --- | --- |
| tek_next/input_protection.py | `_cancel_semi_auto` | 65 | 调用 | `trigger.cancel()` |
| tek_next/input_protection.py | `start` | 74 | 调用 | `self.monitor.wait_until_ready(timeout_seconds=0.75)` |
| tek_next/input_protection.py | `observe_frame` | 78 | 调用 | `self._cancel_semi_auto()` |
| tek_next/input_protection.py | `observe_frame` | 79 | 调用 | `self.clock()` |
| tek_next/input_protection.py | `observe_frame` | 80 | 调用 | `self._cancel_semi_auto()` |
| tek_next/input_protection.py | `observe_frame` | 83 | 调用 | `self._cancel_semi_auto()` |
| tek_next/input_protection.py | `observe_frame` | 85 | 调用 | `self._cancel_semi_auto()` |
| tek_next/input_protection.py | `observe_frame` | 92 | 调用 | `self._cancel_semi_auto()` |
| tek_next/input_protection.py | `observe_frame` | 96 | 调用 | `self._cancel_semi_auto()` |
| tek_next/input_protection.py | `_reason` | 134 | 调用 | `self.clock()` |
| tek_next/input_protection.py | `_reason` | 136 | 调用 | `self.guard.dispatch_block_reason()` |
| tek_next/input_protection.py | `_reason` | 138 | 调用 | `self._keys_clear(binding)` |
| tek_next/input_protection.py | `stop` | 235 | 调用 | `self.monitor.stop()` |
| tek_next/list_loop.py | `__init__` | 48 | 状态赋值 | `self.phase = "STOPPED"` |
| tek_next/list_loop.py | `arm` | 67 | 调用 | `self.combat_used.clear()` |
| tek_next/list_loop.py | `pause` | 88 | 状态赋值 | `self.phase = "PAUSED"` |
| tek_next/list_loop.py | `require_session_review` | 96 | 调用 | `self.pause("AP 会话变化；目标或施法事件可能在断线期间变化，需人工核查后继续")` |
| tek_next/list_loop.py | `prepare_plan_save` | 141 | 调用 | `self.stop("保存方案：恢复未完成的父行")` |
| tek_next/list_loop.py | `prepare_plan_save` | 143 | 状态赋值 | `self.phase = "PAUSED"` |
| tek_next/list_loop.py | `reset` | 151 | 调用 | `self.stop(reason)` |
| tek_next/list_loop.py | `reset` | 156 | 状态赋值 | `self.phase = "STOPPED"` |
| tek_next/list_loop.py | `stop` | 177 | 状态赋值 | `self.phase = "STOPPED"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 189 | 返回状态 | `return "UNKNOWN", "AP 会话身份未知"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 202 | 返回状态 | `return "UNKNOWN", "AP 会话变化；列表进度保留，等待连续的新鲜观察"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 209 | 调用 | `self.stop("施法事件代次倒退，疑似插件重载；需重新启动列表循环")` |
| tek_next/list_loop.py | `_observe_lifecycle` | 213 | 返回状态 | `return "UNKNOWN", "目标范围运行需要有效的施法事件代次"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 216 | 返回状态 | `return "UNKNOWN", "施法事件代次未能确认"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 221 | 返回状态 | `return "UNKNOWN", "目标代次未知；请更新 Format 10 插件并等待有效观察"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 245 | 返回状态 | `return "UNKNOWN", "当前步骤需要战斗状态，但公开状态未知"` |
| tek_next/list_loop.py | `_observe_lifecycle` | 249 | 调用 | `self.combat_used.clear()` |
| tek_next/list_loop.py | `_enter_group` | 395 | 返回状态 | `return "UNKNOWN", "技能组启用状态未知"` |
| tek_next/list_loop.py | `_enter_group` | 399 | 返回状态 | `return "UNKNOWN", "技能组首个技能身份尚未验证"` |
| tek_next/list_loop.py | `_enter_group` | 403 | 返回状态 | `return "UNKNOWN", target_note` |
| tek_next/list_loop.py | `_enter_group` | 405 | 返回状态 | `return "UNKNOWN", "技能组条目含尚未迁移的旧版条件字段"` |
| tek_next/list_loop.py | `_enter_group` | 408 | 返回状态 | `return "UNKNOWN", behavior_reason` |
| tek_next/list_loop.py | `_enter_group` | 410 | 返回状态 | `return "UNKNOWN", "技能组使用组内轮次；父条目次数必须为 1"` |
| tek_next/list_loop.py | `_enter_group` | 413 | 返回状态 | `return "UNKNOWN", "技能组每目标一次需要目标实体身份"` |
| tek_next/list_loop.py | `_enter_group` | 419 | 返回状态 | `return "UNKNOWN", reason` |
| tek_next/list_loop.py | `_enter_group` | 421 | 返回状态 | `return "UNKNOWN", "目标代次未知，不能安全启动技能组"` |
| tek_next/list_loop.py | `_enter_group` | 426 | 返回状态 | `return "UNKNOWN", "施法事件身份未知，不能安全启动技能组"` |
| tek_next/list_loop.py | `_enter_group` | 429 | 返回状态 | `return "UNKNOWN", "等待有效且新鲜的公开状态"` |
| tek_next/list_loop.py | `_enter_group` | 434 | 返回状态 | `return "UNKNOWN", trigger_result[1]` |
| tek_next/list_loop.py | `_enter_group` | 438 | 返回状态 | `return "UNKNOWN", strategy_reason or "技能组策略状态未知"` |
| tek_next/list_loop.py | `_enter_group` | 441 | 返回状态 | `return "WAIT", trigger_result[1]` |
| tek_next/list_loop.py | `_enter_group` | 461 | 返回状态 | `return "UNKNOWN", "沿用当前施法已启用，但公开施法身份尚未确认"` |
| tek_next/list_loop.py | `_enter_group` | 470 | 返回状态 | `return "UNKNOWN", "沿用当前施法缺少有效的精确身份或起手序号"` |
| tek_next/list_loop.py | `_enter_group` | 473 | 返回状态 | `return "UNKNOWN", "沿用当前施法的首步策略状态未知"` |
| tek_next/list_loop.py | `_enter_group` | 478 | 返回状态 | `return "UNKNOWN", step_trigger[1]` |
| tek_next/list_loop.py | `_observe_adopted_cast` | 506 | 返回状态 | `return "WAIT", "已沿用匹配的当前施法，等待精确成功或失败事件"` |
| tek_next/list_loop.py | `_observe_adopted_cast` | 549 | 返回状态 | `return "WAIT", "已沿用匹配的当前施法，等待精确成功或失败事件"` |
| tek_next/list_loop.py | `_inspect_spell` | 553 | 返回状态 | `return "UNKNOWN", "当前列表条目格式未知", None` |
| tek_next/list_loop.py | `_inspect_spell` | 557 | 返回状态 | `return "UNKNOWN", "条目启用状态未知", None` |
| tek_next/list_loop.py | `_inspect_spell` | 559 | 返回状态 | `return "UNKNOWN", "技能身份尚未验证", None` |
| tek_next/list_loop.py | `_inspect_spell` | 561 | 返回状态 | `return "UNKNOWN", "技能组中不允许嵌套技能组", None` |
| tek_next/list_loop.py | `_inspect_spell` | 565 | 返回状态 | `return "UNKNOWN", target_note, None` |
| tek_next/list_loop.py | `_inspect_spell` | 567 | 返回状态 | `return "UNKNOWN", "条目含尚未迁移的旧版条件字段", None` |
| tek_next/list_loop.py | `_inspect_spell` | 570 | 返回状态 | `return "UNKNOWN", behavior_reason, None` |
| tek_next/list_loop.py | `_inspect_spell` | 574 | 返回状态 | `return "UNKNOWN", "每目标一次需要公开的精确目标身份", None` |
| tek_next/list_loop.py | `_inspect_spell` | 581 | 返回状态 | `return "UNKNOWN", "技能精确 ID 无效", None` |
| tek_next/list_loop.py | `_inspect_spell` | 583 | 返回状态 | `return "UNKNOWN", "魔杖／自动攻击等持续动作的专用交接状态机尚未迁移", None` |
| tek_next/list_loop.py | `_inspect_spell` | 586 | 返回状态 | `return "UNKNOWN", "等待有效且新鲜的公开状态", None` |
| tek_next/list_loop.py | `_inspect_spell` | 591 | 返回状态 | `return "UNKNOWN", trigger_result[1], None` |
| tek_next/list_loop.py | `_inspect_spell` | 595 | 返回状态 | `return "UNKNOWN", strategy_reason or "策略条件状态未知", None` |
| tek_next/list_loop.py | `_inspect_spell` | 598 | 返回状态 | `return "WAIT", trigger_result[1], None` |
| tek_next/list_loop.py | `_inspect_spell` | 602 | 返回状态 | `return "UNKNOWN", "动作目录未知", None` |
| tek_next/list_loop.py | `_inspect_spell` | 605 | 返回状态 | `return "UNKNOWN", identity_note or "精确技能动作缺失或无绑定", None` |
| tek_next/list_loop.py | `_inspect_spell` | 636 | 返回状态 | `return "WAIT", "技能不可用且未启用跳过：" + ", ".join(unavailable), None` |
| tek_next/list_loop.py | `_inspect_spell` | 637 | 返回状态 | `return "UNKNOWN", "不可用跳过设置未知", None` |
| tek_next/list_loop.py | `_inspect_spell` | 639 | 返回状态 | `return "UNKNOWN", "技能学习、被动、可用性、资源或范围状态未知：" + ", ".join(unknown), None` |
| tek_next/list_loop.py | `_inspect_spell` | 643 | 返回状态 | `return "UNKNOWN", "技能按键身份无效", None` |
| tek_next/list_loop.py | `_inspect_spell` | 645 | 返回状态 | `return "UNKNOWN", "技能按键与其他动作冲突", None` |
| tek_next/list_loop.py | `_inspect_spell` | 693 | 返回状态 | `return "UNKNOWN", "条目含有无法解释的非默认资格条件", None` |
| tek_next/list_loop.py | `_inspect_spell` | 694 | 返回状态 | `return "UNKNOWN", "固定列表策略或公开资格未知", None` |
| tek_next/list_loop.py | `_inspect_current` | 700 | 返回状态 | `return "UNKNOWN", "当前列表条目格式未知", None` |
| tek_next/list_loop.py | `_inspect_current` | 711 | 返回状态 | `return "UNKNOWN", "技能组维持策略需要有效且新鲜的公开状态", None` |
| tek_next/list_loop.py | `_inspect_current` | 717 | 调用 | `self.stop("技能组维持条件结束，已按设置停止派发")` |
| tek_next/list_loop.py | `_inspect_current` | 721 | 返回状态 | `return "UNKNOWN", reason or "技能组维持条件状态未知", None` |
| tek_next/list_loop.py | `_inspect_current` | 725 | 调用 | `self.stop(reason)` |
| tek_next/list_loop.py | `_inspect_current` | 730 | 返回状态 | `return "WAIT", reason, None` |
| tek_next/list_loop.py | `prepare` | 772 | 返回状态 | `return {"status": "UNKNOWN", "reason": self.reason}` |
| tek_next/list_loop.py | `_finish_group` | 815 | 调用 | `self.stop("技能组完成后无法安全记录父策略触发额度")` |
| tek_next/list_loop.py | `succeeded` | 871 | 调用 | `self.stop("精确成功后无法安全记录触发额度")` |
| tek_next/maintenance_dispatch.py | `__init__` | 112 | 状态赋值 | `self.phase='STOPPED'` |
| tek_next/maintenance_dispatch.py | `stop` | 142 | 状态赋值 | `self.phase='LOCKED' if self.attempted else 'STOPPED'` |
| tek_next/maintenance_dispatch.py | `choose` | 190 | 状态赋值 | `self.phase='STOPPED'` |
| tek_next/maintenance_dispatch.py | `choose` | 192 | 状态赋值 | `self.phase='STOPPED'` |
| tek_next/maintenance_dispatch.py | `choose` | 228 | 状态赋值 | `self.phase='STOPPED'` |
| tek_next/maintenance_dispatch.py | `choose` | 344 | 状态赋值 | `self.reason=('公开技能资格未通过：' if value is False else '公开技能资格未知：')+label` |
| tek_next/maintenance_dispatch.py | `seal` | 379 | 状态赋值 | `self.phase='LOCKED'` |
| tek_next/maintenance_journal.py | `_read` | 34 | 状态赋值 | `active=dict(data,status='PENDING',stage='INPUT_UNKNOWN')` |
| tek_next/qt_prototype/workbench.py | `__init__` | 70 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `__init__` | 71 | 状态赋值 | `self.maintenance_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `__init__` | 73 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `__init__` | 74 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `sync_dispatch_toggle` | 235 | 调用 | `self.dispatch_toggle.blockSignals(True)` |
| tek_next/qt_prototype/workbench.py | `sync_dispatch_toggle` | 332 | 调用 | `self.dispatch_toggle.blockSignals(False)` |
| tek_next/qt_prototype/workbench.py | `_hud_recommendation_report` | 511 | 返回状态 | `return {'status':'UNKNOWN','candidate':None,'rows':[],'reason':'职业或已保存方案未知'}` |
| tek_next/qt_prototype/workbench.py | `_hud_recommendation_report` | 518 | 返回状态 | `return {'status':'UNKNOWN','candidate':None,'rows':[],'reason':'运行职业与实时职业不一致'}` |
| tek_next/qt_prototype/workbench.py | `toggle_dispatch` | 551 | 调用 | `self.stop_maintenance('从工作台开关停止')` |
| tek_next/qt_prototype/workbench.py | `toggle_dispatch` | 553 | 调用 | `self.pause_priority('手动暂停')` |
| tek_next/qt_prototype/workbench.py | `stop_current_dispatch` | 558 | 调用 | `self.stop_maintenance('用户结束运行意图')` |
| tek_next/qt_prototype/workbench.py | `stop_current_dispatch` | 560 | 调用 | `self.stop_priority('用户结束运行意图')` |
| tek_next/qt_prototype/workbench.py | `reset_dispatch_progress` | 572 | 调用 | `self.stop_priority('用户重置运行进度')` |
| tek_next/qt_prototype/workbench.py | `reset_dispatch_progress` | 578 | 调用 | `self.priority_group_consumed.clear()` |
| tek_next/qt_prototype/workbench.py | `reset_dispatch_progress` | 585 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `show_software_settings` | 674 | 调用 | `self.hud.set_locked(dialog.hud_locked.isChecked())` |
| tek_next/qt_prototype/workbench.py | `_sync_loop_mode` | 695 | 调用 | `self.sequence_loop.blockSignals(True)` |
| tek_next/qt_prototype/workbench.py | `_sync_loop_mode` | 697 | 调用 | `self.sequence_loop.blockSignals(blocked)` |
| tek_next/qt_prototype/workbench.py | `update_loop_mode` | 704 | 调用 | `self.stop_priority('列表循环方式已修改')` |
| tek_next/qt_prototype/workbench.py | `_build` | 743 | 调用 | `self.stop_priority('手动停止')` |
| tek_next/qt_prototype/workbench.py | `_build` | 746 | 调用 | `self.stop_priority('手动停止')` |
| tek_next/qt_prototype/workbench.py | `discard` | 853 | 调用 | `self.history.clear()` |
| tek_next/qt_prototype/workbench.py | `discard` | 853 | 调用 | `self.future.clear()` |
| tek_next/qt_prototype/workbench.py | `checkpoint` | 855 | 调用 | `self.future.clear()` |
| tek_next/qt_prototype/workbench.py | `refresh_plans` | 897 | 调用 | `selection.blockSignals(True)` |
| tek_next/qt_prototype/workbench.py | `refresh_plans` | 898 | 调用 | `self.plan_model.clear()` |
| tek_next/qt_prototype/workbench.py | `refresh_plans` | 928 | 调用 | `selection.clearSelection()` |
| tek_next/qt_prototype/workbench.py | `refresh_plans` | 929 | 调用 | `selection.blockSignals(blocked)` |
| tek_next/qt_prototype/workbench.py | `clear_plan` | 982 | 调用 | `self.selected[3].clear()` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1033 | 调用 | `selection.blockSignals(True)` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1036 | 调用 | `selection.clearSelection()` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1037 | 调用 | `selection.blockSignals(blocked)` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1042 | 状态赋值 | `state='启用' if enabled is True else '停用' if enabled is False else '未知'` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1049 | 状态赋值 | `state='启用' if active is True else '停用' if active is False else '未知'` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1079 | 调用 | `selection.clearSelection()` |
| tek_next/qt_prototype/workbench.py | `refresh_rows` | 1081 | 调用 | `selection.blockSignals(blocked)` |
| tek_next/qt_prototype/workbench.py | `select_row` | 1133 | 调用 | `self.strategy_model.clear()` |
| tek_next/qt_prototype/workbench.py | `select_row` | 1133 | 调用 | `self.clear_inline()` |
| tek_next/qt_prototype/workbench.py | `select_row` | 1136 | 调用 | `w.blockSignals(True)` |
| tek_next/qt_prototype/workbench.py | `select_row` | 1195 | 调用 | `w.blockSignals(False)` |
| tek_next/qt_prototype/workbench.py | `show_strategies` | 1229 | 调用 | `self.strategy_model.clear()` |
| tek_next/qt_prototype/workbench.py | `update_qualification_diagnostic` | 1280 | 返回状态 | `return yes if value is True else no if value is False else 'UNKNOWN'` |
| tek_next/qt_prototype/workbench.py | `status` | 1280 | 返回状态 | `return yes if value is True else no if value is False else 'UNKNOWN'` |
| tek_next/qt_prototype/workbench.py | `select_condition` | 1358 | 调用 | `self.clear_inline()` |
| tek_next/qt_prototype/workbench.py | `select_condition` | 1360 | 调用 | `self.clear_inline()` |
| tek_next/qt_prototype/workbench.py | `_refresh_library` | 1468 | 调用 | `self.library_model.clear()` |
| tek_next/qt_prototype/workbench.py | `_refresh_library` | 1486 | 状态赋值 | `state='已学' if learned is True else '未学' if learned is False else '已学状态未知'` |
| tek_next/qt_prototype/workbench.py | `delete_row` | 1733 | 调用 | `rows.clear()` |
| tek_next/qt_prototype/workbench.py | `reorder_path` | 1760 | 调用 | `rows.clear()` |
| tek_next/qt_prototype/workbench.py | `_focus_disarms` | 1769 | 调用 | `self.pause_priority('工作台获得焦点')` |
| tek_next/qt_prototype/workbench.py | `start_protection` | 1774 | 状态提示 | `self.protection_label.setText('输入保护：等待采集新帧' if ok else '输入保护：监控未就绪或启动失败')` |
| tek_next/qt_prototype/workbench.py | `start_protection` | 1775 | 调用 | `self.protection.stop()` |
| tek_next/qt_prototype/workbench.py | `stop_protection` | 1778 | 调用 | `self.stop_maintenance('输入保护停止')` |
| tek_next/qt_prototype/workbench.py | `stop_protection` | 1779 | 调用 | `self.stop_priority('输入保护停止')` |
| tek_next/qt_prototype/workbench.py | `stop_protection` | 1781 | 调用 | `self.protection.stop()` |
| tek_next/qt_prototype/workbench.py | `arm_maintenance` | 1807 | 调用 | `self.protection.stop()` |
| tek_next/qt_prototype/workbench.py | `arm_maintenance` | 1812 | 状态赋值 | `self.maintenance_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `arm_maintenance` | 1816 | 状态提示 | `self.maintenance_status.setText('增益维护：已手动启动持续评估；按列表顺序等待首个明确满足的条目')` |
| tek_next/qt_prototype/workbench.py | `arm_maintenance` | 1820 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `arm_maintenance` | 1820 | 调用 | `self.maintenance_run.stop()` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1859 | 调用 | `self.protection.stop()` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1862 | 调用 | `self.sequence_run.stop('优先级方案运行中')` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1864 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1881 | 状态提示 | `self.priority_status.setText(('优先级派发：已继续；运行历史与技能组进度已保留' if resume_paused else '优先级派发：已手动启动连续评估；等待游戏门禁、APL策略与魔兽前台'))` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1890 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1890 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `arm_priority_once` | 1892 | 调用 | `self.priority_group_run.pause('继续失败；保留技能组进度')` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1936 | 调用 | `self.protection.stop()` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1940 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1948 | 状态提示 | `self.sequence_status.setText(('列表循环派发：已继续；当前步骤、重复数和额度已保留' if resume_sequence else '列表循环派发：已手动启动；等待游戏门禁、当前步骤策略与输入保护'))` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1953 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1954 | 调用 | `self.sequence_run.stop('启动失败')` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1956 | 调用 | `self.sequence_run.pause('继续失败；保留列表进度')` |
| tek_next/qt_prototype/workbench.py | `arm_sequence` | 1958 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `pause_priority` | 1966 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `pause_priority` | 1967 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `pause_priority` | 1972 | 调用 | `self.priority_group_consumed.clear()` |
| tek_next/qt_prototype/workbench.py | `pause_priority` | 1977 | 状态提示 | `self.priority_status.setText('优先级派发：已暂停；策略历史与匹配方案的技能组进度已保留')` |
| tek_next/qt_prototype/workbench.py | `pause_priority` | 1982 | 调用 | `self.sequence_run.pause(reason)` |
| tek_next/qt_prototype/workbench.py | `pause_priority` | 1985 | 状态提示 | `self.sequence_status.setText('列表循环派发：已暂停；当前步骤、重复数、额度和技能组进度已保留')` |
| tek_next/qt_prototype/workbench.py | `stop_priority` | 1992 | 调用 | `self.pause_priority(reason)` |
| tek_next/qt_prototype/workbench.py | `stop_priority` | 1993 | 状态赋值 | `was_active=self.priority_active or self.priority_run.phase in ('ARMED','LOCKED') or self.priority_run.attempted` |
| tek_next/qt_prototype/workbench.py | `stop_priority` | 1994 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `stop_priority` | 1994 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `stop_priority` | 2008 | 调用 | `self.priority_group_consumed.clear()` |
| tek_next/qt_prototype/workbench.py | `stop_priority` | 2012 | 调用 | `self.sequence_run.stop(reason)` |
| tek_next/qt_prototype/workbench.py | `prepare_workspace_save` | 2028 | 调用 | `self.pause_priority('保存工作区')` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2087 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2098 | 调用 | `self.pause_priority('输入器未调用，但尝试记录无法安全结清')` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2102 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2112 | 调用 | `self.stop_priority('未调用尝试审计记录失败')` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2118 | 调用 | `self.stop_priority('无法安全重建未发送尝试')` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2119 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2135 | 调用 | `self.pause_priority('输入结果未知；待人工核查')` |
| tek_next/qt_prototype/workbench.py | `retry_unconfirmed_dispatch` | 2139 | 调用 | `self.sequence_run.pause('输入结果未知；不自动重发')` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2149 | 返回状态 | `return '运行意图已结束'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2151 | 返回状态 | `return '没有确认输入调用已发生'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2153 | 返回状态 | `return '施法回执状态不允许安全重评'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2155 | 返回状态 | `return '观察到其他技能施法，但本次尝试缺少可关联终态；不能证明没有起手'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2157 | 返回状态 | `return '已观察到施法起手但没有精确终态；结果未知，不能自动重评'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2158 | 返回状态 | `return '当前观察帧缺失'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2160 | 返回状态 | `return '当前 AP 帧身份未知'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2162 | 返回状态 | `return 'AP 会话与本次请求不一致'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2164 | 返回状态 | `return 'WAIT：当前 AP 帧过期，等待新鲜状态'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2165 | 返回状态 | `return 'WAIT：游戏仍报告施法中或施法状态未知'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2168 | 返回状态 | `return '公开施法事件身份不可用'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2173 | 返回状态 | `return '请求发出后施法事件序号变化，无法证明没有起手'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2178 | 返回状态 | `return '施法事件记录与公开序号不一致'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2181 | 返回状态 | `return '人工输入代次变化，保留待核查锁'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2183 | 返回状态 | `return '持久尝试记录未处于可能已调用输入阶段'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2185 | 返回状态 | `return '已保存的运行方案已变化'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2189 | 返回状态 | `return 'WAIT：当前技能按键身份暂不可确认'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2192 | 返回状态 | `return 'WAIT：当前技能按键身份暂不可确认'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2193 | 返回状态 | `return 'WAIT：输入保护尚未就绪'` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2195 | 返回状态 | `return 'WAIT：输入保护暂不放行：'+str(reason)` |
| tek_next/qt_prototype/workbench.py | `_no_start_retry_block` | 2196 | 返回状态 | `return None` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2222 | 调用 | `self.retry_unconfirmed_dispatch('无起手超时审计记录写入失败',event_sequence)` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2225 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2225 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2226 | 状态提示 | `self.priority_status.setText('派发已锁定：无起手超时已记录，但持久尝试无法结清；需人工核查')` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2227 | 状态提示 | `self.sequence_status.setText('列表循环已锁定：持久尝试无法结清；需人工核查')` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2231 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2239 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2240 | 状态提示 | `self.priority_status.setText('派发已停止：重试已结清但审计日志写入失败')` |
| tek_next/qt_prototype/workbench.py | `retry_after_no_start_timeout` | 2241 | 状态提示 | `self.sequence_status.setText('列表循环已停止：重试已结清但审计日志写入失败')` |
| tek_next/qt_prototype/workbench.py | `wait_or_retry_unconfirmed_dispatch` | 2256 | 调用 | `self.retry_unconfirmed_dispatch('施法回执无法关联：'+str(self.priority_receipt.failure_code)+'；'+self.priority_receipt.reason+'；保留待核查记录',event_sequence)` |
| tek_next/qt_prototype/workbench.py | `wait_or_retry_unconfirmed_dispatch` | 2265 | 调用 | `self._no_start_retry_block(fields,event_sequence)` |
| tek_next/qt_prototype/workbench.py | `wait_or_retry_unconfirmed_dispatch` | 2267 | 调用 | `self.retry_after_no_start_timeout(fields,event_sequence)` |
| tek_next/qt_prototype/workbench.py | `wait_or_retry_unconfirmed_dispatch` | 2275 | 调用 | `self.retry_unconfirmed_dispatch(reason,event_sequence)` |
| tek_next/qt_prototype/workbench.py | `stop_maintenance` | 2281 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `stop_maintenance` | 2281 | 调用 | `self.maintenance_run.stop()` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2314 | 状态提示 | `self.maintenance_status.setText('审计日志不可写，不能解除锁定')` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2315 | 状态提示 | `self.maintenance_status.setText('锁定记录无法清除')` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2315 | 调用 | `self.maintenance_journal.clear()` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2319 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2320 | 状态赋值 | `self.maintenance_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2321 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2322 | 调用 | `self.sequence_run.pause('旧锁已由用户核查解除；等待显式继续')` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2327 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `clear_maintenance_lock` | 2328 | 状态提示 | `self.maintenance_status.setText('旧尝试已由用户手动核查并解除；未推断成功')` |
| tek_next/qt_prototype/workbench.py | `toggle_observation` | 2333 | 调用 | `self.stop_observation()` |
| tek_next/qt_prototype/workbench.py | `start_observation` | 2338 | 状态提示 | `self.observe_action.setText('停止 Format 10 观察')` |
| tek_next/qt_prototype/workbench.py | `start_observation` | 2338 | 状态提示 | `self.state.setText('等待 Format 10 观察')` |
| tek_next/qt_prototype/workbench.py | `stop_observation` | 2341 | 调用 | `self.stop_maintenance('AP 观察停止')` |
| tek_next/qt_prototype/workbench.py | `stop_observation` | 2342 | 调用 | `self.pause_priority('AP 观察停止')` |
| tek_next/qt_prototype/workbench.py | `stop_observation` | 2344 | 调用 | `self.observer.stop()` |
| tek_next/qt_prototype/workbench.py | `stop_observation` | 2350 | 调用 | `self.observer.events.get_nowait()` |
| tek_next/qt_prototype/workbench.py | `stop_observation` | 2352 | 状态提示 | `self.state.setText('观察已停止'+self._identity_summary())` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2358 | 调用 | `self.stop_maintenance('实时职业身份变化或未知')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2375 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2376 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：回执状态日志不可写；未决锁保留')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2384 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2385 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：终态日志或持久尝试结清失败；需人工核查')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2390 | 状态赋值 | `self.maintenance_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2400 | 状态提示 | `self.maintenance_status.setText('增益维护：已由'+_receipt_basis_text(observed)+'核实'+('成功' if terminal=='SUCCEEDED' else '失败')+ '；至少等待 750 毫秒，并在下一次工作台轮询后重新评估当前列表和光环／CDM状态')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2403 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2404 | 状态提示 | `self.maintenance_status.setText('增益维护已停止：无法建立下一轮评估')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2406 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2409 | 状态提示 | `self.maintenance_status.setText('增益维护：本次施法回执已核实；持续意图已停止')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2412 | 状态提示 | `self.maintenance_status.setText('增益维护：已发送；等待匹配的施法回执或唯一同技能公开失败终态')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2414 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2414 | 状态赋值 | `self.maintenance_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2415 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：回执无法安全关联：'+self.maintenance_receipt.reason+'；持久锁保留')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2417 | 状态提示 | `self.maintenance_status.setText('增益维护：已发送；等待带公开事件身份的有效观察帧')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2420 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2421 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：输入结果未知，需人工核查；不会自动重试')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2426 | 调用 | `self.stop_maintenance()` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2426 | 状态提示 | `self.maintenance_status.setText('增益配置已修改，实验已停止')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2428 | 调用 | `self.stop_maintenance('输入保护未运行')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2431 | 调用 | `self.stop_maintenance()` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2431 | 状态提示 | `self.maintenance_status.setText('增益实验已停止：诊断日志不可用')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2434 | 状态提示 | `self.maintenance_status.setText('增益维护：精确回执已确认；等待状态刷新后重新评估')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2463 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2464 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：异常后无法安全结清未调用记录')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2466 | 调用 | `self.stop_maintenance()` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2466 | 状态提示 | `self.maintenance_status.setText('增益实验已停止：内部异常 '+type(exc).__name__)` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2478 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2479 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：确认输入器未调用，但尝试记录无法安全结清')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2482 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2483 | 状态提示 | `self.maintenance_status.setText('增益维护已暂停：记录或输入保护异常；输入阶段 '+self.maintenance_run.input_outcome+'，游戏结果仍以公开回执为准')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2492 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2493 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：结果日志写入失败；输入结果需人工核查')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2496 | 状态赋值 | `self.maintenance_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2499 | 状态赋值 | `self.maintenance_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2501 | 状态提示 | `self.maintenance_status.setText('增益维护已锁定：'+self.maintenance_run.input_outcome+'；游戏结果未知，持久锁保留；需人工核查')` |
| tek_next/qt_prototype/workbench.py | `tick_maintenance` | 2503 | 状态提示 | `self.maintenance_status.setText('增益维护已停止：已确认输入器未调用；本轮未派发')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2521 | 调用 | `self.pause_priority('AP 会话变化；输入尝试保留待人工核查')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2522 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：AP 会话变化且存在未决尝试；核查后可继续原步骤')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2526 | 调用 | `self.pause_priority('AP 会话变化；技能组目标上下文待人工核查')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2527 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：AP 会话变化，技能组目标代次已重置；核查后才能继续')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2531 | 调用 | `self.pause_priority('AP 会话变化后无法重建当前候选')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2535 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2538 | 调用 | `self.pause_priority('AP 会话变化且审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `update_priority_combat_lifecycle` | 2540 | 状态提示 | `self.priority_status.setText('优先级派发：AP 会话已变化；策略历史保留，等待下一帧连续观察')` |
| tek_next/qt_prototype/workbench.py | `observe_priority_target_generation` | 2583 | 调用 | `self.pause_priority('目标变化已观察，但审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `observe_priority_target_generation` | 2584 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：目标变化审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `apply_priority_target_boundary` | 2607 | 调用 | `self.pause_priority('目标变化后无法重新建立优先级观察状态')` |
| tek_next/qt_prototype/workbench.py | `apply_priority_target_boundary` | 2612 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `apply_priority_target_boundary` | 2615 | 调用 | `self.pause_priority('目标变化历史已重置，但审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `apply_priority_target_boundary` | 2616 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：目标变化历史重置后审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `_confirm_auto_attack` | 2632 | 调用 | `self.retry_unconfirmed_dispatch('攻击状态确认日志写入失败，保留核查')` |
| tek_next/qt_prototype/workbench.py | `_confirm_auto_attack` | 2634 | 调用 | `self.retry_unconfirmed_dispatch('攻击状态记录无法结清，保留核查')` |
| tek_next/qt_prototype/workbench.py | `_confirm_auto_attack` | 2636 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2649 | 状态提示 | `self.priority_status.setText('优先级派发：实时职业身份未知；保留意图并等待有效公开身份')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2652 | 调用 | `self.stop_priority('已确认的实时职业变化')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2695 | 调用 | `self.retry_unconfirmed_dispatch('回执状态日志写入失败；持久尝试保留待核查', event_state.get('序号'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2706 | 调用 | `self.retry_unconfirmed_dispatch('精确回执已观察，但终态日志或持久记录结清失败；待人工核查', event_state.get('序号'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2720 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2723 | 状态提示 | `self.priority_status.setText('优先级派发已停止：技能组成功回执与当前步骤不匹配')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2744 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2744 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2744 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2746 | 状态提示 | `self.priority_status.setText('优先级派发已锁定：精确成功已确认，但无法安全保存条件触发额度')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2760 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2765 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2788 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2788 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2794 | 调用 | `self.wait_or_retry_unconfirmed_dispatch( event_state.get('序号') if isinstance(event_state,dict) else None,fields)` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2797 | 调用 | `self.retry_unconfirmed_dispatch(self.priority_receipt.reason, event_state.get('序号') if isinstance(event_state,dict) else None)` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2800 | 调用 | `self.wait_or_retry_unconfirmed_dispatch(fields=fields)` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2803 | 调用 | `self.retry_unconfirmed_dispatch('输入器未完成发送或未取得可用回执')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2809 | 状态提示 | `self.priority_status.setText('优先级派发：施法回执已核实；等待重新评估间隔')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2813 | 调用 | `self.stop_priority('已保存的活动方案变化')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2813 | 状态提示 | `self.priority_status.setText('优先级派发：已保存的活动方案变化，已停止')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2815 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2818 | 调用 | `self.stop_priority('审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2818 | 状态提示 | `self.priority_status.setText('优先级派发已停止：审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2895 | 调用 | `self.stop_priority(self.priority_run.reason)` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2896 | 状态提示 | `self.priority_status.setText('优先级技能组已停止：'+self.priority_run.reason)` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2912 | 调用 | `self.stop_priority('技能组完成后无法安全记录优先级触发额度')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2913 | 状态提示 | `self.priority_status.setText('优先级技能组已锁定：触发额度无法安全保存')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2931 | 调用 | `self.stop_priority(self.priority_run.reason)` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2936 | 调用 | `self.stop_priority(group_report.get('reason','技能组已停止'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2937 | 状态提示 | `self.priority_status.setText('优先级技能组已停止：'+group_report.get('reason','状态机停止'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2940 | 调用 | `self.pause_priority(group_report.get('reason','AP 会话变化；技能组目标上下文待人工核查'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2941 | 状态提示 | `self.priority_status.setText('优先级技能组已暂停：'+group_report.get('reason','目标上下文待人工核查'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2949 | 状态提示 | `self.priority_status.setText('优先级技能组：'+ ('沿用的当前施法已成功' if adopted_success else '沿用的当前施法失败或被打断')+ ('；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success else '；等待至少 150 毫秒及下一次工作台轮询后重新评估当前步骤'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2965 | 状态提示 | `self.priority_status.setText('优先级技能组：'+ ('沿用的当前施法已成功；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success else '沿用的当前施法失败或被打断；等待至少 150 毫秒及下一次工作台轮询后重评当前步骤'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2977 | 状态提示 | `self.priority_status.setText('优先级派发已锁定：未调用记录无法安全结清；输入器未调用')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2978 | 调用 | `self.pause_priority('内部异常')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2982 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：内部异常 '+type(exc).__name__+ ('；输入器未调用' if not self.priority_run.external_call_started else '；输入结果需核查'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2994 | 调用 | `self.retry_unconfirmed_dispatch('输入器未调用，但持久记录无法安全结清')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2997 | 调用 | `self.pause_priority('输入或审计状态持久记录失败')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 2998 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：记录写入失败；输入阶段 '+self.priority_run.input_outcome+ ('；游戏结果等待公开回执' if self.priority_input_sent else '；本次输入器未调用'))` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 3007 | 调用 | `self.pause_priority('派发结果审计日志写入失败')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 3008 | 状态提示 | `self.priority_status.setText('优先级派发已暂停：结果日志写入失败；未决输入保留核查锁')` |
| tek_next/qt_prototype/workbench.py | `tick_priority` | 3011 | 调用 | `self.retry_unconfirmed_dispatch(self.priority_run.input_outcome)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3015 | 状态提示 | `self.sequence_status.setText('列表循环：实时职业身份未知；保留进度并等待有效公开身份')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3018 | 调用 | `self.stop_priority('已确认的实时职业变化')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3041 | 调用 | `self.retry_unconfirmed_dispatch('列表回执状态日志写入失败；持久尝试保留待核查', event_state.get('序号'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3051 | 调用 | `self.retry_unconfirmed_dispatch('列表精确回执已观察，但终态日志或持久记录结清失败；待人工核查', event_state.get('序号'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3056 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3058 | 状态提示 | `self.sequence_status.setText('列表循环已锁定：'+self.sequence_run.reason)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3062 | 状态赋值 | `self.priority_input_sent=False` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3064 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3064 | 调用 | `self.priority_run.stop()` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3070 | 调用 | `self.stop_priority('运行配置或输入保护状态变化')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3071 | 状态提示 | `self.sequence_status.setText('列表循环：本次尝试结果已核实；运行配置或保护状态变化，已停止')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3078 | 状态提示 | `self.sequence_status.setText('列表循环：上次施法'+('成功' if terminal=='SUCCEEDED' else '失败')+ '已由'+_receipt_basis_text(observed)+'核实；'+ ('推进到下一步；等待至少 50 毫秒及下一次工作台轮询后继续' if terminal=='SUCCEEDED' else '保留当前步骤；等待至少 150 毫秒及下一次工作台轮询后重试'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3083 | 调用 | `self.wait_or_retry_unconfirmed_dispatch( event_state.get('序号') if isinstance(event_state,dict) else None,fields)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3086 | 调用 | `self.retry_unconfirmed_dispatch(self.priority_receipt.reason, event_state.get('序号') if isinstance(event_state,dict) else None)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3089 | 调用 | `self.wait_or_retry_unconfirmed_dispatch(fields=fields)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3093 | 调用 | `self.retry_unconfirmed_dispatch('输入器未完成发送或未取得可用回执')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3098 | 状态提示 | `self.sequence_status.setText('列表循环：施法回执已核实；等待重新评估间隔')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3102 | 调用 | `self.stop_priority('已保存的列表循环活动方案变化')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3103 | 状态提示 | `self.sequence_status.setText('列表循环：已保存的活动方案变化，已停止')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3105 | 调用 | `self.stop_priority('输入保护未运行')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3105 | 状态提示 | `self.sequence_status.setText('列表循环：输入保护未运行，已停止')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3108 | 调用 | `self.stop_priority('审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3108 | 状态提示 | `self.sequence_status.setText('列表循环已停止：审计日志不可用')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3119 | 调用 | `self.stop_priority(report['reason'])` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3119 | 状态提示 | `self.sequence_status.setText('列表循环已停止：'+report['reason'])` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3121 | 调用 | `self.pause_priority(report['reason'])` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3122 | 状态提示 | `self.sequence_status.setText('列表循环已暂停：'+report['reason']+'；核查后可继续当前进度')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3125 | 状态赋值 | `self.priority_active=False` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3132 | 状态提示 | `self.sequence_status.setText('列表循环：'+('沿用的当前施法已成功' if adopted_success else '沿用的当前施法失败或被打断')+ ('；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success else '；等待至少 150 毫秒及下一次工作台轮询后重试当前步骤'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3145 | 状态提示 | `self.sequence_status.setText('列表循环：'+('沿用的当前施法已成功' if adopted_success else '沿用的当前施法失败或被打断')+ ('；等待至少 50 毫秒及下一次工作台轮询后继续' if adopted_success else '；等待至少 150 毫秒及下一次工作台轮询后重试当前步骤'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3155 | 调用 | `self.stop_priority(self.priority_run.reason)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3155 | 状态提示 | `self.sequence_status.setText('列表循环已停止：'+self.priority_run.reason)` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3183 | 状态提示 | `self.sequence_status.setText('列表循环已锁定：未调用记录无法安全结清；输入器未调用')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3184 | 调用 | `self.pause_priority('内部异常')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3188 | 状态提示 | `self.sequence_status.setText('列表循环已暂停：内部异常 '+type(exc).__name__+ ('；输入器未调用' if not self.priority_run.external_call_started else '；输入结果需核查'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3202 | 调用 | `self.retry_unconfirmed_dispatch('列表循环输入器未调用，但持久记录无法安全结清')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3205 | 调用 | `self.pause_priority('输入或审计状态持久记录失败')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3206 | 状态提示 | `self.sequence_status.setText('列表循环已暂停：记录写入失败；输入阶段 '+self.priority_run.input_outcome+ ('；游戏结果等待公开回执' if self.priority_input_sent else '；本次输入器未调用'))` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3215 | 调用 | `self.pause_priority('派发结果审计日志写入失败')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3216 | 状态提示 | `self.sequence_status.setText('列表循环已暂停：结果日志写入失败；未决输入保留核查锁')` |
| tek_next/qt_prototype/workbench.py | `tick_sequence` | 3219 | 调用 | `self.retry_unconfirmed_dispatch(self.priority_run.input_outcome)` |
| tek_next/qt_prototype/workbench.py | `_poll_once` | 3306 | 调用 | `self.observer.events.get_nowait()` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3374 | 调用 | `self.stop_maintenance('工作台关闭')` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3375 | 调用 | `self.stop_priority('工作台关闭')` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3377 | 调用 | `self.protection.stop()` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3381 | 调用 | `self.timer.stop()` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3382 | 调用 | `self.hud_visibility_timer.stop()` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3383 | 调用 | `self.performance_timer.stop()` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3384 | 调用 | `self.icon_timer.stop()` |
| tek_next/qt_prototype/workbench.py | `closeEvent` | 3386 | 调用 | `self.observer.stop()` |
| tek_next/receipt_matcher.py | `observe` | 48 | 返回状态 | `return self._ambiguous('EVENT_CONTINUITY_UNKNOWN','施法事件连续性未知')` |
