# 公开能力目录与证据边界

本轮代码为已实现、离线测试范围见[报告](FIELD_TEST_REPORT.md)；0.3 版目标客户端实机验证尚未进行。历史正样本按来源、客户端、场景及技能保留，不扩展为当前 0.3 的通过结果。`PUBLIC` 指指定样本的 Lua 可读值；`DISPLAY_ONLY` 指原生 UI 可以消费但 Lua 不能据此运算；`UNKNOWN` 指无证据或受限；`UNSUPPORTED` 指本实验未实现或未纳入结构化状态。

## 资源

格式6新增生命、当前资源和法力的原生颜色曲线观察：五档映射及异常回退已实现、离线通过；用户确认本次生命和法力实机验证成功，日志包含法师战斗和脱战的颜色档位记录。具体覆盖边界及其他职业资源仍待验证。桌面识别结果标记 `NATIVE_VISUAL`，是近似区间；不把颜色视为Lua公开原值。原始公开接口仍按下表分别诊断。

| 来源 | 客户端与证据 | 状态及限制 |
|---|---|---|
| `UnitHealth`／`UnitHealthMax` | TEFProbe 无限版 1.60.1 build 70235 / 法师 S1–S2；圣骑士 S28；本机 `TEProbe/TEFProbe/KNOWN_CAPABILITIES.md` | 历史当前生命存在 Secret，上限公开；不代表每个场景或本次截图相同。0.3 分别显示各接口原因；当前实机待测。 |
| `UnitPower`／`UnitPowerMax` | 同上；TEF 0.14.1 build70338 [S72](../../../Tactic%20Echo%20Forever/docs/FIELD_REPORT_2026-10-11_TEF_0141_S72.md) | 历史当前 Mana 为 Secret、上限可公开；不能据上限或其他显示恢复当前值。本次截图的具体原因仍待 0.3 诊断。 |
| 能量与连击点 | TEProbe 无限版 build70374 / 潜行者 S149，`TEProbe/TEProbe/docs/FIELD_REPORT_2026-10-14_ROGUE_S149_COMBO_POINTS.md` | 所测连击点有公开数值，当前能量为 Secret；不推及其他职业与资源。 |

## 技能

冷却染色实验已实现并离线通过：`C_Spell.GetSpellCooldownDuration(id, true)` 获取请求忽略公共冷却的时长对象，`IsActive()` 的结果经 `C_CurveUtil.EvaluateColorFromBoolean` 直接交给纹理颜色，桌面显示对象活动／不活动。接口缺失、调用失败或无法识别显示未知；未读取秘密布尔。2026-12-02 三个指定技能有战斗中活动及恢复不活动的日志样本，用户反馈似乎可用，详见[实机记录](FIELD_TEST_REPORT.md)。独立公共冷却隔离对照、无冷却与充能技能尚待实测，不能将结果直接视为完整施法资格。

技能观察补充公开 `C_Spell.IsSpellUsable` 的第二返回值“资源不足”和 `C_Spell.IsSpellInRange(id, "target")` 的目标范围结果。每项独立处理受限、缺失和调用失败；接口可用不等于当前一定可以释放，范围返回无数据也不等于超出范围。锥形、地面指定等技能的目标范围语义须实测。精确身份匹配时，公开未学、资源不足、目标存在且超距或接口不可用显示相应阻断；没有已确认阻断时综合状态为未知。该综合判断已实现、离线通过，实机待验证。

2026-12-02 用户对 `1326082`、`10161`、`10216` 反馈脱战可观察、战斗受限；对应实机日志中三者战斗冷却均为受限，但公开可用性均为真。脱战出现公开 `0/0` 和非 `0/0`，不能仅凭非零判断独立冷却；详见[实机记录](FIELD_TEST_REPORT.md)。

三个槽位是人工指定的精确 ID，不扫描技能书。`C_Spell.GetSpellInfo` 只检查公开返回的 `spellID` 是否匹配；`IsPlayerSpell` 检查已学；`C_Spell.IsSpellUsable` 单独检查可用布尔；`C_Spell.GetSpellCooldown` 的 `startTime`、`duration` 仅在两项公开时分别读取，显示公开 `0/0` 或非 `0/0`，不推断剩余时间或完整就绪。每项的缺接口、调用失败、Secret、类型和无数据保持未知。玩家施法事件仅在 `unit` 与精确 `spellID` 公开匹配时记录最近事件，不保存 castGUID，不从结束推断成功。

TEFProbe 无限版 build70235 法师 S15–S17 对 133、116、6603 的可用性有公开样本，但冷却 `IsZero` 战斗样本为 Secret；S23 的 116 可用与缺资源均有真／假样本。这不验证 0.3 的接口路径、用户三个具体技能或完整冷却语义。普通读条、瞬发冷却和引导三个槽位在 0.3 中均待用户实机验证。

## 光环

| 观察路径 | 分类 | 证据与边界 |
|---|---|---|
| `C_UnitAuras.GetPlayerAuraBySpellID` 对 168、1459 | `PUBLIC` 历史脱战正样本 | 无限版法师 build70235，168 的 S1–S4、1459 的 S4；战斗查询 nil，不能解释为光环不存在。0.3 尚未接入结构化查询，不等于当前已验证。 |
| 11426、400647、400624、400588 的定点查询 | `UNKNOWN` | 上述法师样本无正样本；nil 不是不存在，不能外推。 |
| 20154 按名称光环查询 | `PUBLIC` 历史有限样本 | 无限版圣骑士 build70235 S31 脱战 27 次公开字段，但不能确认返回 Aura 的精确 ID；定点查询仍 nil。 |
| 原生 UI 消费 Secret Boolean | `DISPLAY_ONLY` | 无限版法师 S6 可传给支持的原生显示接口，结果仍受限；不回读显示，不转为结构化真值。 |
| CDM 活动框架 | `UNKNOWN` | 无限版法师 S1／S3／S4 目录可命中但 frame 缺失；正式服 12.1.0 build69933 的 CDM 样本不能外推到无限版，更不能将 frame 状态等同光环真值。 |
| 十个指定光环观察 | `UNKNOWN`／公开命中 | 已接入定点查询及精确 ID 检查；仅公开命中时显示命中，其余保留具体未知原因。新增实现尚待本客户端逐项实机验证，nil 不证明未激活。 |

来源另见 `G:/Desktop/CODES/TEProbe/TEProbe/docs/KNOWN_CAPABILITIES.md`、`BUFF_PROBE_2026-09-21.md`、`CDM_FINDINGS_AND_TE_INTEGRATION.md`。其中正式服和无限版证据分别保留，不读取任何其他插件的 SavedVariables。

## 本轮十项

| 精确 ID | 桌面参考名称 | 实机状态 |
|---|---|---|
| 10157 | 奥术智慧 | 待验证 |
| 10220 | 冰甲术 | 待验证 |
| 22783 | 魔甲术 | 待验证 |
| 460939 | 暴风城之力（参考） | 待验证 |
| 10937 | 真言术：韧 | 待验证 |
| 14818 | 神圣之灵 | 待验证 |
| 400670 | 寒冰指（参考） | 待验证 |
| 400589 | 飞弹连射（参考） | 待验证；按用户更正的精确 ID 观察 |
| 12536 | 节能施法 | 待验证 |
| 400573 | 奥术冲击（参考） | 待验证 |

法师前三项来自本仓库职业静态目录；其余参考资料包括 [10937](https://zephras.com/forever/enUS/spell/10937/)、[14818](https://zephras.com/forever/enUS/spell/14818/)、[12536](https://zephras.com/forever/enUS/spell/12536/)、[400573](https://zephras.com/forever/enUS/spell/400573/)、[460939](https://wofwforever.com/en/guides/wow-forever-world-buffs/)、[400670](https://www.curseforge.com/wow/addons/forever-frost-alert)及[400589](https://wow-forever.gg/db/spells/400588-missile-barrage/)。名称只是显示参考，不用名称、职业、邻近 ID 或目录推断光环活动；客户端精确 ID 的公开名称可在游戏内输入 `/tefstatelab auras` 查看。


## 原生颜色条第2版

公开矩阵仍按原十项保留命中或未知；另外使用11项原生视觉条件。智慧10157、魔甲22783沿用旧AP2默认按钮显隐，热力400625新增三层原生应用条。桌面记录NATIVE_VISUAL质量，与公开Aura查询分开。初始化后可在战斗中由原生控件更新；战斗中首次载入等待脱战，不将未初始化当作未匹配。新版颜色条14格，新增版本标记；本轮75项离线测试通过，真实战斗表现尚待复核。
