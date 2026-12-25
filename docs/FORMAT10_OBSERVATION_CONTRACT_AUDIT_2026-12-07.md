# Format 10 AP 观察契约专项审计

日期：2026-12-07

## 审计结论

已确认 CDM 原生视觉颜色与当前桌面 Format 10 观察器不一致：游戏端 `Format10CDM.lua` 将原生布尔直接交给 `C_CurveUtil.EvaluateColorFromBoolean`，颜色为绿 `(40,255,40)`／红 `(255,40,40)`；桌面观察器却把原因码 `8` 的 CDM 格也交给光环通用绿／黄解码。结果是 CDM 不活动时输出红色，但桌面不能识别，值留在 `UNKNOWN`。本轮已为 CDM 增加独立颜色表和解码分支。公开 CDM 的字节状态不依赖颜色，此问题不影响公开状态。

本轮没有修改 Format 10 帧布局、校验、尺寸、游戏端状态语义、APL 条件或任何派发／输入代码。光环与 CDM 的原生视觉状态继续保留 `NATIVE_VISUAL / OBSERVATION_ONLY`，不能充当 `PUBLIC` 状态。

## 实际桌面解码入口

桌面实际入口是 [`Observer.run_format10`](../tek_next/bridge.py)：它创建 [`Format10Observer`](../tek_next/format10_observer.py)，每次采集后调用 `reader.read(...)`；该方法调用 [`format10_wire.decode_frame`](../tek_lab/format10_wire.py) 解出公开字节和独立视觉像素，再按字段语义构造状态。

历史 [`decode_arcane_probe`](../tek_lab/visual_colors.py) 与相应 `test_arcane_probe_decodes_reserved_cells...` 只验证旧视觉颜色辅助路径，不能证明当前 `Format10Observer` 的 CDM 解码正确。本轮新增的往返用例调用当前观察器的 `read`，不把旧辅助测试计入当前链路证据。

## CDM 双链路

| 链路 | 游戏端判定及输出 | 桌面结果 | 未知处理 |
| --- | --- | --- | --- |
| 公开 CDM | `ActiveObservationPlan.activeCDM` 仅在状态为非秘密且类型正确时写入 `status=1/2, reason=0`；`Format10CDM.write` 序列化状态和精确身份 | `Format10Observer` 仅接受启用、状态与原因码一致的记录，输出 `PUBLIC` 来源及 `PUBLIC` 质量；1 为真，2 为假 | 原因码、启用标志、状态不一致，或受限／失败状态均不作为公开真假值 |
| 原生视觉 CDM | 精确目录身份匹配后，将原始 `isActive` 直接传入 `C_CurveUtil.EvaluateColorFromBoolean`；绿色为真、红色为假；AP 状态为 `status=0, reason=8` | 新增 `CDM_VISUAL` 与 `cdm_visual_state`，按游戏端绿／红解码；三个不同 AP 序号确认后输出 `NATIVE_VISUAL / OBSERVATION_ONLY` | 身份原因不是 8、颜色缺失或异常、未达到三序号稳定数时为 `UNKNOWN`；不把值改标为 `PUBLIC` |

测试通过 Lua 运行时执行 `ActiveObservationPlan` 和 `Format10CDM.write`，确认公开真／假字节结果及原生原因码；CDM 原生颜色取自 Lua 染色函数的实际输出。之后由 Lua `Format10Codec.encode` 生成完整颜色矩阵，再经桌面 `format10_wire.decode_frame` 和实际 `Format10Observer.read` 读取。Gamma 1.0／1.2、正反颜色、三序号稳定及来源／质量均有断言。

## 光环存在与阈值

- `Format10Aura.write` 只有在原生容器准备成功后才发布原因码 `9` 和原生观察区就绪位。未就绪、禁用、配置不支持时桌面不输出真假值。
- 普通存在模式的游戏输出为匹配绿 `(72,182,85)`、未匹配黄 `(188,204,76)`。桌面使用通用绿／黄 `VISUAL` 解码，并等待三个不同 AP 序号；结果为 `NATIVE_VISUAL / OBSERVATION_ONLY`。
- 阈值模式将配置阈值写入 AP 元数据，游戏端以黄色底色和绿色原生应用数条显示是否达到门槛；桌面字段含 `condition=threshold` 和阈值，只表达达到／未达到，不表达精确层数。
- [`ActiveObservationPlan.activeAura`](../format10_lab/ActiveObservationPlan.lua) 的公开 API 路径只在读取到身份匹配且 `isHelpful` 与配置一致时返回公开存在；API 缺失、返回 nil、受限或类型／身份异常都保持未知。它不根据未返回记录推导“公开不存在”。
- 离线阈值用例从 Lua 配置读取阈值和状态条颜色，并模拟“全格绿色／全格黄色”的采样点；这不是对 Blizzard `AuraContainer` 状态条填充、层叠或客户端合成的实机证明。尤其是未达到阈值时原生条可能仍有部分填充，最终采样颜色需实机核实。

## 配置、序号与过期

- `Format10Observer` 用会话、帧修订及 CDM／观察计划代次建立原生候选上下文；配置上下文变化会清空稳定候选。候选键还包括槽位及光环／CDM身份和影响显示的配置字段。
- 仅严格递增的 AP 序号增加稳定计数；同一序号的重复截图不增加计数，也不刷新最近有效时刻。颜色切换、坏色、缺槽、页标记消失、配置代次变化会重置或清理候选。
- [`FrameFreshness`](../tek_lab/format10_freshness.py) 的超时为 1.5 秒。重复旧帧超时返回 `STALE`；观察器此时不返回字段并清空原生稳定候选。超时后第一个新序号重新等待，再以新鲜帧开始确认。
- 下游 [`maintenance_preview.py`](../tek_next/maintenance_preview.py) 对策略预览还独立要求字段年龄不超过 0.5 秒；观察器帧为 `OBSERVING` 不代表策略条件必然接受。该门限本轮未改，也未测试派发求值链。
- `format10_wire.py` 仍将视觉格排除在公开字节校验及公开值解码之外；本轮未更改线格式、AP尺寸或 Gamma 候选。

## 离线验证结果

2026-12-07 在 `experiments/tef-next-mvp` 执行：

```text
$testFiles = Get-ChildItem tests -Filter 'test_format10*.py' | ForEach-Object { $_.FullName }
python -m pytest -q @testFiles tests/test_active_observation_plan.py
88 passed
```

覆盖当前桌面观察器、Format 10 Lua 编码器、公开及视觉 CDM、光环存在／阈值、Gamma 1.0／1.2、配置变化、坏色、重复序号、过期及 `ActiveObservationPlan`。`decode_arcane_probe` 测试没有作为本次端到端证据。

**验证边界：**Lua API 和 `AuraContainer` 由离线测试桩代替；Gamma 是矩阵生成器中的显示变换模拟。没有在本轮运行游戏客户端、重载插件、捕获实际 WoW 窗口或观察真实状态条像素，因此游戏内公开 API、原生颜色合成、Qt 实时字段和实机稳定性仍待验证。源码测试通过不等于客户端端到端验收通过。

## 下一次实机只读复核

1. 使用当前实验插件和 Qt 工作台，不开启派发；确认只有一个 AP 信号源运行。
2. 先选一个可公开读取的 CDM 项，检查 AP 的状态／原因码与 Qt 的 `PUBLIC / PUBLIC` 真、假状态一致。
3. 再选一个已验证目录身份的原生 CDM 项，分别令它活动和不活动；确认原因码为 `8`，新 AP 序号连续增长至少三次后 Qt 才出现 `NATIVE_VISUAL / OBSERVATION_ONLY` 正、反值。
4. 对光环普通存在模式分别施加和移除光环；核对原因码 `9`、序号稳定数、颜色、来源和质量。不要把 `UNKNOWN` 当成不存在。
5. 对阈值光环测试低于门槛、达到门槛和离开门槛三种状态，检查实际 3×3 采样格是否落入预期颜色。该项用于确认原生状态条的部分填充与覆盖层绘制。
6. 修改槽位身份、停用／启用或切换角色后，确认旧值立即失效并经过三帧重新确认；停止采集超过 1.5 秒后检查状态为过期／未知。
7. 保存 Qt 诊断和游戏端 AP 页面截图，记录客户端 Build、Gamma、窗口模式、采集后端、会话、序号、原因码、来源及质量。

实机步骤完成前，CDM 与光环视觉颜色只能标记为“源码已实现、离线通过、实机待验证”。本轮没有部署插件或替换候选程序。
