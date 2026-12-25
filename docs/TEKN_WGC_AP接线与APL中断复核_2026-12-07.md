# TEK Next：WGC/AP接线与APL中断复核

更新时间：2026-12-07

## 结论

此前 WGC 仅用于独立窗口预览，没有进入 Format 10/AP 观察链。实际工作台保存的采集后端为 Pillow；运行日志也显示桌面截图后端为 GDI。此配置只能读到可见桌面内容，无法证明后台或被遮挡窗口能被采集。

本轮把 WGC 窗口帧接入现有 Format 10 解码器。代码接线和离线模拟测试不等同于游戏实机验收；遮挡、最小化行为仍需用户在候选程序中实测。

## WGC/AP链路

1. `Observer.run_format10()` 按设置选择 `WgcMatrixCapture`，以魔兽窗口 HWND 创建 `windows-capture` 会话。
2. `WgcMatrixCapture` 接收帧后立即复制像素，将 BGRA 转为 RGB；仅交付尚未被消费的新帧。
3. 按 WGC 帧、窗口矩形和客户区矩形的精确尺寸关系定位并裁切 AP 矩阵。几何不符时拒绝解码。
4. 裁切图像进入现有 `Format10Observer.read()`，使用相同协议解析、CRC、会话和字段质量检查。
5. 等待新帧超时会使观察状态过期；不复用旧帧，不静默回退到 GDI/Pillow。观察会话创建失败、窗口结束或尺寸不符时均保持无效／未知。

`windows-capture==2.0.1` 的 Python API 根据处理器函数名注册回调，要求函数名为 `on_frame_arrived` 与 `on_closed`。本轮将原先无效的匿名回调改为命名函数，并让离线假捕获器校验回调名称。[项目 API 源码](https://github.com/NiiightmareXD/windows-capture/blob/main/windows-capture-python/windows_capture/__init__.py)

设置项保存在 TEK Next 软件设置中。当前本机已有配置曾保存为 `pillow`，所以即使程序包含 WGC，也不会自动使用 WGC。选择“连接与采集 → Windows Graphics Capture（WGC）”并停止后重新开始观察，日志中的 `capture_backend` 才应为 `wgc`。

## 当前窗口识别与后台实测

本机窗口枚举只发现一个可见的游戏主窗口：Forever 安装目录中的 `Wow.exe`，标题“魔兽世界”，类名 `waApplication Window`，客户区为 `1920×1080`。观察器按进程映像名查找唯一可见窗口，并把取得的 HWND 交给 WGC；不按易变化的标题猜窗口。找到多个匹配窗口时拒绝选择。新增 `capture_target` 日志记录进程路径、PID、HWND、窗口标题／类名、客户区和窗口边界。

候选 `dist/tef-next-wgc-ap-20261207-r4/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe` 已运行并选用 WGC。把 Qt 工作台置前后，魔兽进程处于后台；日志显示 `capture_backend=wgc`、目标为上述游戏 HWND，Format 10 质量为 `VALID`。会话 `948393332` 中帧序号持续从 `2491` 增加至 `2977`。这证明当前客户机在无遮挡的 AP 区域、游戏后台状态下可捕获并识别 AP；没有验证把其他窗口覆盖在 AP 矩阵上，也没有验证最小化或长时间稳定。

本次运行数据目录日志为 `C:\Users\CZW\AppData\Local\TEKNextQtWorkspace\logs\tef-lab-20261207-093122-6635060f.jsonl`。窗口标题、进程身份和坐标来自当时的本机枚举，不应当作其他电脑上的常量。

WGC只改变只读画面来源，不改变 `Format10Observer`、APL条件来源或派发保护。后台/遮挡观察成功，不代表允许后台输入；真实派发仍受游戏前台和窗口身份检查约束。最小化时客户端可能停止产生新帧；此时预期数据过期或未知，不能承诺继续读取。

## APL仅尝试一次后的中断

检查本机日志 `TEKNextQtWorkspace/priority-audit/tef-lab-20261207-085442-f56c5f90.jsonl`：

- 对 `SpellID 10181` 记录一次 `priority_attempt_sealed`、一次 `priority_input_calling` 和一次 `priority_attempt`。
- `priority_attempt` 的 `input_sent=true` 表示桌面输入调用返回成功，不证明游戏已接收按键或施法成功。
- 随后回执成为 `AMBIGUOUS`，原因是终态事件没有匹配已确认的起手身份；记录中没有精确匹配事件及 `priority_attempt_resolved`。
- 程序按保护规则停止且不自动重发。持久记录仍为 `PENDING / INPUT_CALLING`，该状态继续阻止新派发，直至人工核对后从工作台解除。

旧审计只保存事件最新序号26和空匹配结果，没有保存事件类型、SpellID与令牌；对应 AP 状态日志也没有保留该时刻的事件窗口，因此不能区分“只有终态而未观察到起手”、castGUID不一致、SpellID不一致或其他事件路径。根因未知，不能将其归因于发送键、分页、前台或特定技能条件。

随后补全 `ReceiptMatcher` 失败分类，并在回执状态变化及未确认尝试日志中记录有界的公开事件证据：`receipt_failure_code`、尝试事件基线、预期 SpellID、已确认的起手令牌及最多8条事件序号／类型／SpellID／数值化令牌。原始castGUID、按键内容及受限状态不进入日志。工作台中止提示现在显示具体匹配原因。该修改已构建并由候选 r6 运行（PID `4088`），尚无新的游戏派发实测；它提供下一次定位证据，不改变任何门禁或锁定规则。

锁定时，主工作台顶部会显示醒目的提示和“核查并解除旧锁定…”按钮；“文件”菜单保留同一操作入口。此前旧入口只在“文件”菜单，诊断停靠栏又默认收起，容易被误认为没有解除控件。新增按钮只调用现有人工核查流程，不会跳过确认或按键恢复保护。

另外修复了未知回执后每个界面时钟周期重复记 `priority_attempt_unconfirmed` 的日志问题：本地运行标记会停止，持久锁不会清除。回归测试确认停止后的后续时钟不会重复写同一失败事件。此修改不会将未知回执转为成功，不会恢复自动重试。

Format 10 公共状态日志也已修正：签名递归忽略帧身份、采集时间和嵌套 `observed_at`；真实状态变化时写完整状态，此外每5秒写一次轻量帧心跳。初次未修复日志在约两分钟产生约10.3 MiB，主要由于逐帧重复写入；修复后候选约两分钟日志约1.32 MiB，增加10秒仅新增约3 KiB心跳记录。该短时数据不等于30分钟性能验收。

## 离线验证与限制

WGC单元测试覆盖 BGRA/RGB 转换、矩阵裁切、窗口几何拒绝、无新帧超时，以及 `Observer.run_format10()` 将图像交给既有 Format 10 解码器。Qt设置和目标窗口信息也有自动化覆盖。本机后台短时实测如上；完全遮挡、最小化和长时稳定仍未验证。

后续回执诊断和锁定入口修改的实验全套为 `932 passed, 3 skipped`，25条既有 Pillow 弃用警告；Qt构建专项 `69 passed`，Python语法编译及 `git diff --check` 通过。新独立候选 `dist/tef-next-wgc-ap-20261207-r6/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe` 的构建及 `--smoke-test` 通过，SHA-256 为 `F3A46445B53236163A4C07F88B792E4CFABD23585A8C975C027296CDD32C959C`，当前已启动（PID `4088`）。尚无新的真实派发测试。

实机需要分别检查前台、后台无遮挡、部分遮挡、完全遮挡、最小化及还原；观察日志确认 `backend=wgc`、会话序号持续增长、Format 10质量有效。观察期间保持派发停止。之后如复测派发，单独核对输入调用、起手事件、精确终态和 APL 行推进；不得因未确认尝试而自动清除锁。

最终离线测试、Qt候选构建、哈希和用户实测结果应追加到[当前状态](CURRENT_STATUS.md)，并将实际待测步骤维护在[测试计划](TEST_PLAN.md)。

## 2026-12-07 连续派发复核与失败回落修正

用户随后报告“已派发，但仍然派发一次就停止”。两份新优先级日志均显示第1行已得到一次精确成功回执，随后程序再次评估并选中同一技能：

- `tef-lab-20261207-101136-667f6ffa.jsonl`：`SpellID 20163`、第1行输入调用返回成功；类型3起手与类型8成功事件 `castToken=1` 精确匹配。约半秒后再次尝试同技能，仅观察到序号3、类型9、SpellID `20163`、令牌2，旧逻辑判为 `TERMINAL_WITHOUT_MATCHED_START` 并停止。
- `tef-lab-20261207-101154-27e7df53.jsonl`：`SpellID 25780`、第1行输入调用返回成功；序号4起手与序号5成功事件 `castToken=3` 精确匹配。随后再次尝试同技能，仅观察到序号6、类型9、SpellID `25780`、令牌4，旧逻辑同样判为 `TERMINAL_WITHOUT_MATCHED_START` 并停止。

独立工作区中当前 Paladin `single` 方案只有两行（`25780` 与 `20163`），没有策略条件。派发时对应动作目录公开状态为已学习、可用、资源足够且冷却就绪。成功后优先级APL会从首行重新求值，所以无条件且仍公开就绪的第1行会继续胜出；这与固定序列逐行推进不同。若期望成功后换到下一项，APL须用光环、CDM或其它策略条件让上一项不再满足。

本次修正的回执规则：在会话、输入代次、事件环连续性和精确 SpellID 检查均通过，且本次只有一条新事件时，类型9／11可确认本次请求失败；不要求失败事件前一定出现起手，因为客户端可能在起手前拒绝技能。它只记为 `FAILED`，保留该失败事件的公开令牌作证据，不当作 castGUID 起手令牌，不推进成功计数。缺字段、多个新事件、序号缺口、SpellID 不同、输入变化、无起手的成功／中断仍旧歧义并保持锁定。

优先级APL在本轮暂跳过已确认失败的行，继续尝试较低优先级中明确满足的行；成功后清除本轮失败集合并从第一行重评；若所有剩余行明确不满足，则在既有150毫秒间隔后清除失败集合并重扫。条件未知时不会把失败行当成成功，也不会清除锁。固定列表循环仍保留失败后重试同一步的语义。桌面预览与派发共用相同的失败行过滤规则。

截至上述历史记录，请求 `32ee20c02d0545989467928c5020c8e9`、SpellID `25780`、会话 `1180061022`、事件基线5 仍为 `PENDING / INPUT_CALLING`。其后于本地时间10:57:13.299记录用户人工确认解锁；r7实测结果如下。

候选交付结果：实验全量 `936 passed, 3 skipped`（25条既有 Pillow 弃用警告），Qt专项 `70 passed`，PyInstaller独立 `onedir` 构建及 `--smoke-test` 通过。r7 已在 `dist/tef-next-wgc-ap-20261207-r7/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe` 启动，PID `29056`，SHA-256 `73F3EAD35DA162866CE2C823E99AE0E9240EEB0BAB10E2906B7ACEB9BDE13105`。更新时只关闭精确路径匹配的实验 r6，未操作正式 TEK。该次历史交付时r7尚未进行实机连续派发验收，后续日志结果见下节。

## 2026-12-07 10:57 实机连续失败回落与成功回执

审计文件 `C:\Users\CZW\AppData\Local\TEKNextQtWorkspace\priority-audit\tef-lab-20261207-105714-a9d57a44.jsonl` 记录同一优先级运行会话的8次输入尝试，均为 `input_sent=true`。第1行 `SpellID 25780` 一次精确成功后，出现4次同 ID 的单条类型9公开失败终态，分别结清为 `FAILED`；失败行都只在该优先级轮次暂时跳过。其间第2行 `SpellID 20163` 成功3次，每次均有匹配的类型3起手和类型8成功事件，`SpellID` 与令牌7、9、11一致。这证明该次实机运行中失败回落和多次成功回执均按预期工作。

末次第1行失败于本地10:57:20.182结清。随后出现 `manual_input_held`、`manual_wait_freshness` 和 `window_process_mismatch` 等等待原因，10:57:23.148 的 `priority_stopped` 由工作台开关触发。日志没有显示自动停止或成功后用尽次数；该证据覆盖短时多轮，不覆盖长时间连续运行。最后请求 `713801a35c2a4e44984acff26aabb1f9` 的状态为 `FAILED / RESOLVED`，没有待核查输入锁。完整当前说明见[当前状态](CURRENT_STATUS.md)和[测试计划](TEST_PLAN.md)。
