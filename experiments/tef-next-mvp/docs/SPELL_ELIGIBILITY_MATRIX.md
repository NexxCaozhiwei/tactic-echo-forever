# 技能资格与适用性矩阵

更新时间：2026-12-08

## 范围与结论

本专项只修改 `experiments/tef-next-mvp`。对照原版 `Custom.lua`、`State.lua`、`Conditions.lua`、`Engine.lua`、`Dispatch.lua` 及新版 Format 10 与 Qt 源码；不修改正式 TEF、正式 TEK、TEAP v3 或 Format 10 线协议。

新版此前复用了原版 `Conditions.ActionTerms` 的资格字段，却没有移植 `Custom.Read` 对技能目标属性的解释。结果是把动作栏颜色 `in_range` 当作所有技能对当前 `target` 的通用资格。该字段实际只是 `C_Spell.IsSpellInRange(id, "target")` 的查询结果；自身技能、地面目标技能、无目标状态以及目标关系未知时，它不能一概解释成“超距”。

本轮增加独立技能属性目录与资格解释。仅当同一 Forever 产品、Build、职业的公开法术书快照提供精确身份时，才使用其技能元数据。新版依原版 `Custom.Read` 的公开 API 回退顺序分类：`minRange=0`、`maxRange=0`、`harmful=false` 为 `self`；`harmful=true` 为 `enemy`；`helpful=true` 且 `harmful=false` 为 `friendly`。这些 API 不能区分地面目标、目标中心 AOE 与自身中心 AOE，因此这些操作仍须来自精确配置，不能从效果标志推断。AP 原始状态和 `NATIVE_VISUAL` 来源不改写，四态资格为 `TRUE`、`FALSE`、`UNKNOWN`、`NOT_APPLICABLE`。

## 适用性矩阵

| 技能或资格 | 原版语义依据 | Format 10 可观察依据 | 新版处理 | 结论 |
| --- | --- | --- | --- | --- |
| 自身技能 | `APL/Custom.lua` `Read`：`minRange=0`、`maxRange=0`、`harmful=false` 时目标为 `self`；`APL/State.lua` `ReadAction` 对 `self` 不查询当前单位范围 | 法术书公开 `GetSpellInfo` 范围、`IsSpellHarmful`、`SpellHasRange` 属性；动作 AP 范围格仍是另一个字段 | 精确公开元数据匹配时，当前单位范围资格为 `NOT_APPLICABLE`；保留原始 `in_range` | 已整改；合成原版 Lua 差分通过。无目标和原始范围为 false 的离线候选通过 |
| 敌方单位技能 | 原版先用精确技能配置目标，否则依 `harmful=true` 回退为 `enemy`；`ReadAction` 对敌方单位查询 `IsSpellInRange` | 法术书快照包含精确 SpellID 的公开 API 元数据；动作 AP 范围格仍是针对当前 `target` 的查询 | 复刻该回退；只有当前单位关系确认是敌方时，自动模式才解释 `in_range`。关系不匹配或未知时，范围资格保持 `UNKNOWN` | API 回退已离线等价；有害地面技能也可能归入 `enemy`，这是原版回退的边界，不代表已确认目标是单位 |
| 友方单位技能 | 原版先用精确技能配置目标，否则依 `helpful=true`、`harmful=false` 回退为 `friendly`；`FriendlyUnit` 检查目标友好、存活并遵循 `autoSelfCast` | 法术书 API 元数据可形成友方效果关系；AP 不包含客户端自动自施法选择状态 | 复刻 API 回退；目标确认友好或自身后才解释范围。桌面不主动改目标或 `autoSelfCast` | 只读资格解释已实现；实际施法目标由客户端行为决定 |
| 地面目标技能 | 原版对配置目标 `ground` 不以单位 `target` 距离判定；没有该配置时可能按 `harmful=true` 回退为 `enemy` | 当前 AP 无落点／地面目标字段，`in_range` 仍查询 `target` | 只有用户明确指定 `ground` 时，当前单位距离为 `NOT_APPLICABLE`；API 回退本身不确认地面技能，桌面不自动点地 | 当前单位范围误读已整改；地面技能自动识别及落点能力不支持 |
| 自身中心 AOE 与目标中心 AOE | 原版配置可为技能提供目标属性；`harmful`、`helpful` 不是范围中心 API | `GetSpellInfo` 的范围和伤害／有益标记不足以区别玩家中心、目标中心、地面中心 | 未发现可靠公开字段或配置来源时目标中心保持 `UNKNOWN`，不按技能名或少量 SpellID 猜测 | 未实现自动分类，保持未知 |
| `IsSelfBuff` | 原版目标推断没有把该字段当作目标类型 | `SpellbookCatalog` 独立读取 `IsSelfBuff` | 仅展示“效果仅作用于玩家”；不据此判定自身施法、单位距离不适用或目标中心 | 已纠正此前可能的混淆 |
| 被动技能 | 原版 `Custom.Read` 使用 `IsSpellPassive`，被动明确为 true 时不生成主动技能候选；必要时未知元数据不视为已确认主动技能 | Format 10 动作 AP 无被动字段；当前角色法术书快照可用 `IsSpellBookItemPassive` 按精确条目读取 | 明确被动 true 排除；false 正常求值；缺少匹配元数据时保持 UNKNOWN，不单独否决，不猜为主动 | 2026-12-09 用户调整为未知不否决；目录匹配检查仍保留 |
| 属性未知技能 | 原版 `Custom.Read` 无法确定被动／目标属性时会返回具体未知原因 | 当前 AP 不传目标类别、AOE 中心或逐技能被动；资源快照也可能缺失或重复 | 元数据校验精确检查 SpellID、`C_SpellBook` 来源、公开质量和 API 来源；冲突项剔除。资格未知与 `NOT_APPLICABLE` 分开 | 未知不伪装成明确满足 |
| 逐技能失控资格 | 原版 `State.LossOfControl(id)` 调用 `C_Spell.GetSpellLossOfControlCooldownInfo(id)`，与全局 `ProbeControl()` 分离；`ActionTerms` 将逐技能资格列为普通技能条件 | Format 10 当前只输出全局失控类型观察，不输出每个技能的 `isActive` | 移除把全局失控状态映射成逐技能资格的行为；缺失逐技能字段保留 `UNKNOWN` | 协议字段缺失；普通 APL、列表、技能组可能因该资格未知而不能成为候选 |
| 可用、资源、冷却 | 原版 `IsSpellUsable` 的可用结果与资源不足返回值分开；`Ready` 另查实际冷却，普通 APL 是否要求 ready 由 `Engine.RuleNeedsReady` 决定 | Format 10 动作槽分别采样 `IsSpellUsable`、资源不足、当前目标范围和 `cooldown_ready` | 四项分别读写；未知的 `usable`、`power_ok`、`in_range` 按用户已有约束不否决，但仍保持未知；冷却中或冷却未知默认阻断 | 分层已实现；冷却默认阻断是用户指定的 TEFN 产品规则，与原版普通 APL 默认资格并不完全等价 |
| 重复技能身份与按键冲突 | 原版 `Dispatch:Resolve` 按动作栏顺序寻找精确 SpellID 及对应按键；相同技能出现多次不等于不同动作抢占同一按键 | Format 10 动作目录有动作种类、精确 ID、按钮位置及按键 | 选择动作栏顺序中第一个有有效绑定的精确法术；同技能重复身份可共用同一按键，只有不同或未知动作身份占用同键才视为真实冲突。宏解析为该精确技能时按技能身份处理 | 已整改；离线身份和冲突测试通过 |
| 局部动作观察异常与整帧异常 | 原版 `State` 对单动作字段分别保留未知；采样代次或全局状态失效则整次样本无效 | AP 帧有效性、格式、序号及新鲜度独立于某一动作的颜色状态 | 单技能属性缺失／冲突使该技能资格未知，不污染其他动作或 AP 帧；整帧过期、无效或身份损坏仍拒绝整帧 | 分层已实现；离线对照通过 |

## 四态资格与用户配置

- `TRUE`：精确身份和适用性成立，公开值明确为真。
- `FALSE`：精确适用性成立，公开值明确为假；已确认超出相应目标单位范围时才使用。
- `UNKNOWN`：身份、目标关系、属性来源或观察值不足以判定。只允许既有明确规则对 `usable`、`power_ok`、`in_range` 未知不作否决；其他资格仍依自己的规则处理。
- `NOT_APPLICABLE`：该“当前单位距离”对确认的自身技能不适用，或用户明确选择了自身／地面目标操作。它不证明技能支持该目标操作，也不证明真实射程。

用户显式配置的 `range` 条件继续读取原始 `in_range`；技能适用性模型不会自动删除用户策略。明确的原始布尔值仍可按条件判断；原始值 UNKNOWN 时保持 UNKNOWN。现有用户约束允许 `range` 条件 UNKNOWN 不作否决，但诊断中仍保留未知原因，不会将底层观察值改写为 TRUE。

`targetMode` 表示用户选择的目标操作意图，不是从 SpellID 推出的技能属性。TEK 当前只透传既有动作栏按键，不主动选择单位、不更改 `autoSelfCast`、不自动定位地面落点。自动分类未知不会被界面写成“敌方”“友方”或“地面”。

## 原版与新版差异

| 项目 | 原版 | 新版当前行为 | 性质 |
| --- | --- | --- | --- |
| 目标类别来源 | 静态职业技能配置优先，否则按 `GetSpellInfo` 与 `harmful`／`helpful` 回退为自身、敌方、友方 | 同职业／Build 精确法术书快照按相同公开 API 回退；不猜地面目标及 AOE 中心 | API 回退已离线等价；静态目标覆盖、地面和 AOE 中心目录尚未完整迁移 |
| 每技能失控资格 | 逐技能 API 资格和全局失控状态独立 | Format 10 只有全局状态；新版不再代填逐技能资格 | 缺字段，保持未知 |
| 普通 APL 冷却资格 | 通常不强制 ready；显式 ready 条件或配置策略可要求 | 普通 APL、固定列表、技能组、增益维护均默认拒绝冷却中或冷却未知 | 用户明确要求，属于有意差异；不回退该门禁 |
| 未知可用性、资源、范围 | 原版条件组合中的 nil 会使 `All` 返回未知 | 用户明确要求这三项未知不否决候选，原始状态仍保留未知 | 用户授权的实验差异；其余未知资格不因此放行 |
| 固定列表跳过 | 有固定序列使用次数、`skipUnavailable` 等语义 | 资格模型与优先级共用；列表仍按自己的 `skipUnavailable` 决定已知不可用项是跳过或等待 | 资格共用，控制流不等价合并 |
| AOE 范围中心及地面落点 | 依赖原版配置与客户端行为 | Format 10 无相应精确公开属性 | 不支持自动分类或自动落点 |

## 已确认的不适用资格

1. 精确公开属性为 `minRange=0`、`maxRange=0`、`harmful=false` 的自身技能：当前 `target` 的单位范围不适用。
2. 用户显式配置自身目标或地面目标操作：单位 `target` 距离不适用于所选操作，但此设置不是技能能力证明。
3. 已知同一技能的多个动作栏身份：重复身份本身不是按键冲突；只在不同／未知动作共用按键时阻断。
4. 玩家效果专属属性 `IsSelfBuff`：它不构成施法目标或当前目标范围资格，不可作为豁免或推断条件。

## 缺少公开数据的资格

| 缺失字段／能力 | 当前依据 | 影响 | 可行方案 |
| --- | --- | --- | --- |
| 精确目标覆盖（地面、玩家中心／目标中心 AOE） | 原版职业技能配置可优先指定目标操作；公开 API 回退不能区分这些操作 | 当前法术书公开元数据与 AP 都没有地面／AOE 中心属性 | 后续评估独立的精确职业配置；不按名称猜测，不更改当前协议 |
| 自身中心／目标中心／地面中心 AOE | 没有已确认的通用公开 API 或结构化配置来源 | 无法把目标距离结果解释为 AOE 有效范围 | 仅在获得公开属性或可靠配置证据后建立分类；不得按名称猜测 |
| 每技能失控冷却 `isActive` | 原版 API 可按 SpellID 查询；Format 10 动作格未编码此值 | 原版 `loss_control_clear` 条件在 TEFN 仍未知，可阻止普通技能候选 | 需提出独立 AP 协议变更方案并测试；本轮不改协议 |
| 实际执行目标操作 | 当前桌面端只读取动作栏按键和策略目标模式；执行器不操作目标选择、地面光标 | 选 `friendly`、`enemy`、`ground` 不代表已验证游戏目标会按期望改变 | 由用户配置和客户端既有按键行为完成；桌面不增加输入操作 |
| 法术书被动状态的新鲜性 | 当前使用匹配产品、Build、职业的已保存公开法术书快照 | 没同步快照、目录冲突或状态未知时被动属性保持 UNKNOWN，不单独否决候选 | 游戏端重载后同步法术书目录；保持精确身份和来源校验 |

## 整改实现与证据

- 新增 [`skill_eligibility.py`](../tek_next/skill_eligibility.py)：统一目标属性来源验证、目标效果关系、单位范围适用性与四态状态。
- [`SpellbookCatalog.lua`](../format10_lab/SpellbookCatalog.lua) 增加公开 `GetSpellInfo` 范围、`IsSpellHarmful`、`IsSpellHelpful`、`IsSelfBuff`、`SpellHasRange` 属性；按原版 API 回退分类自身、敌方和友方，地面／AOE 中心仍未知。没有改变 AP payload。
- [`workbench.py`](../tek_next/qt_prototype/workbench.py) 仅从匹配产品、Build、职业的公开快照装饰桌面观察字段；修正元数据 `source=C_SpellBook` 与 `targetProfileSource=API 列表` 分开保存，避免来源覆盖后校验失败。该目录独立于 Format 10 AP 字段。
- [`strategy_preview.py`](../tek_next/strategy_preview.py) 汇总精确技能属性、被动、效果关系和逐技能失控字段；对宏解析出的精确技能身份保持兼容。
- [`priority_preview.py`](../tek_next/priority_preview.py)、[`list_loop.py`](../tek_next/list_loop.py)、[`maintenance_dispatch.py`](../tek_next/maintenance_dispatch.py) 共用技能资格解释；被动属性未知不视为主动技能，目标单位范围未知按已有授权不否决，冷却未知仍阻断。
- [`maintenance_diagnostics.py`](../tek_next/maintenance_diagnostics.py) 将被动属性、来源和未知原因纳入增益诊断。

原版差分测试直接通过 Lua 5.1 加载原版 `Custom.lua`、`State.lua`、`Conditions.lua`、`PublicConditions.lua`，不以旧的离线 Python 测试替代原版函数。

## 验证状态

- 已实现：目标属性和资格四态、精确来源校验、来源分层、逐技能 LOC 不复用全局 LOC、原始 `in_range` 保留、宏／同技能重复动作身份处理、被动未知不单独否决，明确被动排除。
- 离线通过：`test_skill_eligibility.py` 中原版 Lua 对照及合成公开状态；法术书目录元数据测试；资源清单校验；普通 APL、固定列表、技能组与增益路径回归。最新精确命令和真实结果见 [`CURRENT_STATUS.md`](CURRENT_STATUS.md)。
- 实机通过：本专项没有开展新增游戏内实机验收；没有宣称新属性采集或候选资格在游戏中验收通过。
- 待验证：真实职业法术书属性同步、无目标自身技能、不同目标关系、地面技能及游戏动作结果；匹配法术书快照是否能覆盖测试角色当前所有技能。
- 不支持：从受限／秘密值推导技能属性、自动施放目标切换、自动地面落点、AOE 中心猜测、逐技能 LOC AP 字段（本轮）、改动 AP 线协议。

## 主要源码索引

- 原版：`Tactic Echo Forever/APL/Custom.lua:215`；`Tactic Echo Forever/APL/State.lua:265-318`；`Tactic Echo Forever/APL/Conditions.lua:29-42`；`Tactic Echo Forever/APL/Engine.lua:8-21`；`Tactic Echo Forever/Dispatch.lua:845-884`。
- 新版：`format10_lab/Format10Actions.lua:53-89`；`format10_lab/SpellbookCatalog.lua:30-60,140-157`；`tek_next/skill_eligibility.py:21-109`；`tek_next/strategy_preview.py:33-110`；`tek_next/priority_preview.py:66-370`；`tek_next/list_loop.py:550-705`；`tek_next/maintenance_dispatch.py:280-356`。

## 2026-12-09 法术书依赖专项

原版 `Custom.Read` 优先用精确 ID 调用 `C_Spell.IsSpellPassive`，回退 `IsPassiveSpell`；缺乏静态技能目标目录且被动未知时返回 `CUSTOM_PASSIVE_UNKNOWN`。新版本轮按用户要求显式改变未知被动的否决语义，不宣称此处与原版完全等价。游戏端增加同样的公开精确ID查询，回退保留法术书槽属性；公开来源冲突保持未知，不按名称推断。

本机实际根因：Qt 客户端 Build 71346，旧 PALADIN 快照为 71309，三个技能均收录且 passive=false，但被正确隔离。用户重载后快照更新为71346，三个属性仍为false，证明原采集及保存有效。Qt新增按AP会话变化重新读取目录，避免仅在启动时加载过期快照。构建匹配检查未放松。

新增 `spellbook_attributes.py` 提供没有目录、空目录、产品／Build／职业不匹配、技能未收录、属性未知和身份冲突诊断。修复同一ID的 A/B/A 冲突被后续A重新覆盖的问题；最新同时间快照冲突也剔除。较旧快照不覆盖最新快照。其他目标元数据缺失仍按既有未知适用性解释，不新增静态目录强制依赖。

## 被动属性专项验证结果

完整隔离回归 `1921 passed, 1 skipped, 27 warnings`；候选构建回归 `103 passed`，PyInstaller 与 `--smoke-test` 通过。166 个跟踪 Lua 文件语法及仓库基线契约通过。覆盖明确主动／被动／未知、空目录、Build／职业不匹配、技能未收录、A/B/A冲突、最终APL及维护复核、冷却明确不满足、精确ID查询回退和会话变化只加载一次。

本机真实保存数据经新匹配器确认 `wowf/71346/PALADIN` 为 MATCHED，2495／20116／20925均为 KNOWN 且 passive=false。该证据证明保存目录匹配，不证明真实派发。新精确ID采集API、客户端重载后Qt自动刷新及候选实机行为仍待验证。

游戏端单文件已备份部署，源／目标哈希一致；备份位于 `dist/deployment-backups/TEF_Format10_Probe/passive-20261209-104154`。该次代码在用户前一次重载之后部署，新API需下一次重载才生效；前一次重载生成的71346法术书已经可供桌面使用。
