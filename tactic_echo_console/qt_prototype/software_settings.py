"""Tactic Echo Console 软件设置对话框。"""
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget)


class SoftwareSettingsDialog(QDialog):
    def __init__(self, settings, runtime, *, game_root="", manifest_path="", hud=None,
                 open_logs=None, export_diagnostics=None, clear_logs=None,
                 choose_game_root=None, check_updates=None, deploy_plugin=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("TEK Next 软件设置")
        self.resize(820, 610)
        self.tabs = QTabWidget(self)
        self._build_general(settings)
        self._build_capture(settings)
        self._build_protection(runtime)
        self._build_runtime(runtime)
        self._build_logs(settings, open_logs, export_diagnostics, clear_logs)
        self._build_resources(game_root, manifest_path)
        self._build_update(settings, game_root, choose_game_root, check_updates, deploy_plugin)
        self._build_hud(hud)
        self._build_about(runtime)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(buttons)

    @staticmethod
    def _page(title, description):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        text = QLabel(description)
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(text)
        return page, layout

    def _build_general(self, settings):
        page, layout = self._page("常规", "调整Qt界面读取工作频率和启动时是否连接Format 10观察。界面刷新间隔不会改变游戏端AP采样频率。")
        form = QFormLayout()
        self.poll_interval = QComboBox()
        for value in (50, 100, 200, 300, 500):
            self.poll_interval.addItem(f"{value} 毫秒", value)
        index = self.poll_interval.findData(settings.get("poll_interval_ms", 50))
        self.poll_interval.setCurrentIndex(max(0, index))
        self.auto_observe = QCheckBox("启动工作台后自动开始只读观察")
        self.auto_observe.setChecked(settings.get("auto_start_observation", True) is True)
        self.predispatch_lead = QComboBox()
        for tenths in (1, 2, 3, 4, 5):
            self.predispatch_lead.addItem(f"{tenths / 10:.1f} 秒", tenths)
        selected = settings.get("predispatch_lead", 0.3)
        selected_tenths = round(float(selected) * 10) if type(selected) in (int, float) else 3
        self.predispatch_lead.setCurrentIndex(max(0, self.predispatch_lead.findData(selected_tenths)))
        self.post_cast_interval = QComboBox()
        for hundredths, label in ((0, "关闭"), (75, "0.75 秒"), (100, "1.0 秒"), (150, "1.5 秒"), (200, "2.0 秒")):
            self.post_cast_interval.addItem(label, hundredths)
        selected_interval = settings.get("post_cast_min_interval", 1.5)
        interval_hundredths = round(float(selected_interval) * 100) if type(selected_interval) in (int, float) else 150
        self.post_cast_interval.setCurrentIndex(max(0, self.post_cast_interval.findData(interval_hundredths)))
        self.continue_on_problem = QCheckBox("问题只记录不暂停派发（实验口径）")
        self.continue_on_problem.setChecked(settings.get("continue_dispatch_on_problem", True) is True)
        form.addRow("工作台界面刷新", self.poll_interval)
        form.addRow("启动行为", self.auto_observe)
        form.addRow("预派发提前量", self.predispatch_lead)
        form.addRow("施放后最小间隔", self.post_cast_interval)
        form.addRow("问题处理", self.continue_on_problem)
        layout.addLayout(form)
        note = QLabel("预派发只在当前施法剩余时间不大于所选值时尝试下一跳，且只消费第十版公开精确读条身份。已发出的按键会继续跟踪精确回执，不因前一条施法失败而撤销。\n"
                      "施放后最小间隔按本机发键时间抑制 GCD 内的重复空按，不作为游戏冷却或 GCD 真值；停止宏与物理输入保护不受影响。\n"
                      "勾选“问题只记录不暂停派发”后，内部异常、审计记录失败、回执未知等实验问题会独立记录并继续下一轮；手动暂停、自动模式脱战、停止观察与物理输入保护仍按原规则生效。")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        self.tabs.addTab(page, "常规")

    def _build_capture(self, settings):
        page, layout = self._page("连接与采集", "选择 AP 矩阵采集后端。GDI和Pillow读取可见桌面；WGC直接捕获指定游戏窗口，可避开其他窗口遮挡。窗口最小化时客户端可能停止更新；无新帧会转为未知，绝不沿用旧信号。")
        form = QFormLayout()
        self.capture_backend = QComboBox()
        self.capture_backend.addItem("GDI BitBlt（默认，失败回退）", "gdi")
        self.capture_backend.addItem("Pillow桌面截图", "pillow")
        self.capture_backend.addItem("Windows Graphics Capture（WGC）", "wgc")
        index = self.capture_backend.findData(settings.get("capture_backend", "gdi"))
        self.capture_backend.setCurrentIndex(max(0, index))
        form.addRow("AP矩阵截图后端", self.capture_backend)
        layout.addLayout(form)
        note = QLabel("设置在停止并重新启动观察后生效。WGC只改变只读画面来源，不放宽派发前台、新鲜度、人工输入或身份门禁；实机需分别测试后台、遮挡和最小化。")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        self.tabs.addTab(page, "连接与采集")

    def _build_protection(self, runtime):
        page, layout = self._page("输入保护", "保护规则只读展示。此页不提供降低新鲜度、前台、人工输入或频率门禁的控件。")
        text = QPlainTextEdit()
        text.setReadOnly(True)
        protection = runtime.get("输入保护", {}) if isinstance(runtime, dict) else {}
        text.setPlainText("所有模式：新鲜观察帧、游戏前台及采集窗口一致、实体输入监控健康、人工按键释放、派发按键无冲突、发送前复核。\n"
                          "输入上限：全局不超过 10 次/秒；超过 5 秒内连续 3 次原生输入异常时锁定。\n"
                          "未知回执：默认按“问题只记录不暂停派发”处理，记录独立待核查项后继续下一轮，不推断旧输入成功；关闭该实验选项时回退为停止并要求人工核查。\n\n当前诊断：\n" +
                          json.dumps(protection, ensure_ascii=False, indent=2, default=str))
        layout.addWidget(text, 1)
        self.tabs.addTab(page, "输入保护")

    def _build_runtime(self, runtime):
        page, layout = self._page("运行状态", "当前状态来自本机观察和运行时快照。它不证明实机派发成功，也不将NATIVE_VISUAL转为PUBLIC。")
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(json.dumps(runtime, ensure_ascii=False, indent=2, default=str))
        layout.addWidget(text, 1)
        self.tabs.addTab(page, "运行状态")

    def _build_logs(self, settings, open_logs, export_diagnostics, clear_logs):
        page, layout = self._page("日志与诊断", "诊断包只收集TEK Next本地状态摘要及实验日志；不包含策略工作区、原始截图、宏正文或游戏SavedVariables。日志按大小滚动，默认保留30天。")
        form = QFormLayout()
        self.retention = QComboBox()
        self.manual_receipt_guard = QCheckBox("诊断：人工输入变化时将当前回执判为歧义并转问题处理")
        self.manual_receipt_guard.setChecked(settings.get('diagnostic_manual_receipt_guard',False) is True)
        form.addRow(self.manual_receipt_guard)
        for days in (7, 30, 90):
            self.retention.addItem(f"{days} 天", days)
        index = self.retention.findData(settings.get("log_retention_days", 30))
        self.retention.setCurrentIndex(max(0, index))
        self.log_size = QSpinBox()
        self.log_size.setRange(1, 10)
        self.log_size.setSuffix(" MiB／日志段")
        self.log_size.setValue(settings.get("log_file_size_mb", 2))
        form.addRow("日志保留期", self.retention)
        form.addRow("单段上限", self.log_size)
        layout.addLayout(form)
        actions = QHBoxLayout()
        self.open_logs_button = QPushButton("打开日志目录")
        self.export_button = QPushButton("导出诊断包…")
        self.clear_logs_button = QPushButton("清理过期日志…")
        for button, callback in ((self.open_logs_button, open_logs),
                                 (self.export_button, export_diagnostics),
                                 (self.clear_logs_button, clear_logs)):
            button.setEnabled(callable(callback))
            if callable(callback): button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        layout.addStretch(1)
        self.tabs.addTab(page, "日志与诊断")

    def _build_resources(self, game_root, manifest_path):
        page, layout = self._page("资源管理", "游戏资源仅在本地读取。该页显示当前路径，不写入游戏目录，也不将美术资源放入诊断包。")
        form = QFormLayout()
        self.game_root_label = QLabel(str(game_root or "未设置"))
        self.manifest_label = QLabel(str(manifest_path or "未加载"))
        for label in (self.game_root_label, self.manifest_label):
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("游戏目录", self.game_root_label)
        form.addRow("资源清单", self.manifest_label)
        layout.addLayout(form)
        layout.addStretch(1)
        self.tabs.addTab(page, "资源管理")

    def _build_update(self, settings, game_root, choose_game_root, check_updates, deploy_plugin):
        page, layout = self._page("更新与部署", "启动时与远端 GitHub main 分支对比并同步源码；同步仅允许干净工作树快进，不会覆盖本地未提交修改。发现更新后下载并干净退出，由启动器自动重新启动 TEC。插件部署以本地项目 Tactic Echo Forever 目录为准，与游戏目录逐文件比对，不一致时提示并先备份再替换。")
        form = QFormLayout()
        self.auto_update_enabled = QCheckBox("启动时同步远端 GitHub 最新源码并重启")
        self.auto_update_enabled.setChecked(settings.get("auto_update_enabled", True) is True)
        self.auto_deploy_enabled = QCheckBox("启动时检查并自动部署本地项目插件")
        self.auto_deploy_enabled.setChecked(settings.get("auto_deploy_enabled", True) is True)
        form.addRow(self.auto_update_enabled)
        form.addRow(self.auto_deploy_enabled)
        self.update_game_root = QLabel(str(game_root or "未设置"))
        self.update_game_root.setWordWrap(True)
        self.update_game_root.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("游戏目录", self.update_game_root)
        layout.addLayout(form)
        actions = QHBoxLayout()
        self.choose_game_root_button = QPushButton("设置游戏目录…")
        self.check_updates_button = QPushButton("立即检查远端更新")
        self.deploy_plugin_button = QPushButton("立即检查并部署插件")
        for button, callback in ((self.choose_game_root_button, choose_game_root),
                                 (self.check_updates_button, check_updates),
                                 (self.deploy_plugin_button, deploy_plugin)):
            button.setEnabled(callable(callback))
            if callable(callback):
                button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        note = QLabel("插件目标路径：<游戏目录>/Interface/AddOns/Tactic Echo Forever。\n"
                      "每次部署会在 TEKNextQtWorkspace/deploy-backups 保留旧插件目录副本（最多 5 份）；"
                      "游戏中的 WTF/SavedVariables 不受影响。冻结 EXE 不含源码仓库，源码同步会自动跳过。")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        self.tabs.addTab(page, "更新与部署")

    def _build_hud(self, hud):
        page, layout = self._page("HUD", "标准、简略、最小三种图标布局；完整施法、派发和问题信息可在悬停提示查看。外观设置保存后应用并保存在 TEK Next 窗口设置中。锁定与鼠标穿透状态不改变观察或派发权限。")
        form = QFormLayout()
        self.hud_mode=QComboBox()
        for label,mode in (('标准（260×108）','standard'),('简略（156×60）','mini'),('最小（44×44）','minimal')): self.hud_mode.addItem(label,mode)
        self.hud_preview=QCheckBox('显示后续只读预览图标')
        self.hud_preview.setChecked(hud.preview_enabled if hud is not None else True)
        self.hud_locked = QCheckBox("锁定HUD位置（仍可点击）")
        self.hud_passthrough=QCheckBox('鼠标穿透（关闭后可操作主图标）')
        self.hud_binding=QCheckBox('显示技能键位')
        self.hud_keycap_size=QSpinBox()
        self.hud_keycap_size.setRange(6,20)
        self.hud_keycap_size.setSuffix(' 号')
        self.hud_keycap_size.setValue(getattr(hud,'keycap_font_size',11))
        self.hud_keycap_position=QComboBox()
        for label,key in (('左上','top_left'),('上中','top'),('右上','top_right'),
                          ('左中','left'),('居中','center'),('右中','right'),
                          ('左下','bottom_left'),('下中','bottom'),('右下','bottom_right')):
            self.hud_keycap_position.addItem(label,key)
        index=self.hud_keycap_position.findData(getattr(hud,'keycap_position','top_left'))
        self.hud_keycap_position.setCurrentIndex(max(0,index))
        self.hud_glow=QCheckBox('派发外圈效果')
        self.hud_press=QCheckBox('派发按键下压效果')
        for control,name in ((self.hud_passthrough,'passthrough'),(self.hud_binding,'show_binding'),(self.hud_glow,'command_glow'),(self.hud_press,'command_press')):
            control.setChecked(bool(getattr(hud,name,name!='passthrough')))
        self.hud_scale = QComboBox()
        for value in (50, 75, 100, 125, 150, 175, 200):
            self.hud_scale.addItem(f"{value}%", value)
        if hud is not None:
            self.hud_mode.setCurrentIndex(max(0,self.hud_mode.findData(hud.display_mode)))
            self.hud_locked.setChecked(bool(hud.locked))
            index = self.hud_scale.findData(round(hud.scale * 100))
            self.hud_scale.setCurrentIndex(max(0, index))
        self.hud_binding_diagnostic=QLabel(str(hud.diagnostic_state()['完整键位'] or '无有效推荐键位') if hud is not None else 'HUD不可用')
        self.hud_binding_diagnostic.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow('当前完整键位（只读诊断）',self.hud_binding_diagnostic)
        form.addRow("显示模式",self.hud_mode)
        form.addRow("预览",self.hud_preview)
        form.addRow("交互", self.hud_locked)
        for control in (self.hud_passthrough,self.hud_binding,self.hud_glow,self.hud_press):form.addRow(control)
        form.addRow('键位字号',self.hud_keycap_size)
        form.addRow('键位位置',self.hud_keycap_position)
        form.addRow("缩放", self.hud_scale)
        layout.addLayout(form)
        layout.addStretch(1)
        self.tabs.addTab(page, "HUD")

    def _build_about(self, runtime):
        page, layout = self._page("关于", "Tactic Echo Console 正式版工作台。公开状态观察与受保护输入遵循项目运行契约。")
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(json.dumps({"组件": "Tactic Echo Console", "协议": "Format 10", "构建": runtime.get("构建", {}),
                                     "运行环境": runtime.get("运行环境", {})},
                                    ensure_ascii=False, indent=2, default=str))
        layout.addWidget(text, 1)
        self.tabs.addTab(page, "关于")

    def values(self):
        return {"poll_interval_ms": int(self.poll_interval.currentData()),
                "diagnostic_manual_receipt_guard": self.manual_receipt_guard.isChecked(),
                "capture_backend": self.capture_backend.currentData(),
                "auto_start_observation": self.auto_observe.isChecked(),
                "log_retention_days": int(self.retention.currentData()),
                "log_file_size_mb": self.log_size.value(),
                "predispatch_lead": round(int(self.predispatch_lead.currentData()) / 10, 1),
                "post_cast_min_interval": round(int(self.post_cast_interval.currentData()) / 100, 2),
                "continue_dispatch_on_problem": self.continue_on_problem.isChecked(),
                "auto_update_enabled": self.auto_update_enabled.isChecked(),
                "auto_deploy_enabled": self.auto_deploy_enabled.isChecked()}
