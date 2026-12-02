# 数据目录与分析结论

## 技能数据库的实际范围

这是一组人工整理及生成的用途表，并非游戏全部技能的完整权威数据库。条目存在不证明角色已学、当前可用或已通过无限版实测。正式服和 Forever 数据共存，不能合并后直接作为本项目目录。

| 原始位置 | 内容 | 本项目后续用途 |
| --- | --- | --- |
| `Data/Forever/Rotations.lua` | 职业、天赋树、单体和范围循环，条件、等级链、职业技能集合 | 优先研究的无限版循环与等级参考 |
| `Data/Forever/Defaults.lua` | 默认防御、爆发、职业增益组、分类、持续效果等 | 提取职业增益与技能用途候选 |
| `Data/Forever/Consumables.lua` | 合剂、药剂、卷轴、食物、武器附魔和恢复物品 | 先做只读物品与光环映射；不直接派发 |
| `Data/SimcRotations.lua` | 正式服导入循环 | 仅参考表达结构，不导入正式服身份 |
| `Data/AssistedCombatOrder.lua` | 暴雪循环顺序数据 | 对照算法；不授予无限版技能资格 |
| `Data/SpellCategories.lua` | 防御、治疗、控制及工具分类 | 分类候选，须核对无限版同ID语义 |
| `Data/SpellArchetypes.lua` | 单体、范围、距离、生成与消耗资源等特征 | 目录标签参考 |
| `Data/SpellCooldowns.lua` | 静态基础冷却、充能、非GCD信息 | 诊断参考，不作为当前冷却真值 |
| `Data/InterruptAbilities.lua` | 打断与控制机制、范围和优先级 | 人工核对已学精确ID后建立提示目录 |
| `Data/SelfAuras.lua` | 非叠加自身光环分类，包含坐骑等 | 冗余分类参考，不能整体作为维护白名单 |
| `Data/AuraStacks.lua` | 部分光环层数数据 | 静态研究；不恢复已移除的CDM层数条件 |
| `Data/TargetDots.lua` | 目标持续效果 | 与无限版覆盖项交叉核对 |
| `Data/SpellTransforms.lua` | 技能变体关系 | 审核映射，不合并精确成功身份 |
| `Data/RangeReferences.lua` | 距离参考探针 | 逐项验证，不把未知距离当作可达 |
| `Data/ChanneledSpells.lua` | 引导分类 | 补充施放类型核对 |
| `Data/CCBreakers.lua` | 解除控制能力 | 分类参考 |
| `Data/PrecombatBuffs.lua`、`Data/HealingItems.lua` | 正式服战前物品及治疗物品 | Forever路径使用专用数据，不混用 |

## 增益维护库

职业维护组位于 `SpellDB.lua` 的 `CLASS_MAINTAINED_BUFFS`，Forever专用条目由 `Data/Forever/Defaults.lua` 提供。`group` 是互斥或可替代选项，`default` 是默认施法选项，`auraIDs` 是检测身份，`raidWide` 表示需要考虑队友缺失。默认项仍须经过已学检查，不等于最佳构筑选择。

法师示例：奥术智慧组基础ID1459，光环候选1459、1460、1461、10156、10157；护甲组选项168、7302、6117，检测集合还包含对应等级。这个集合只说明可能的对应关系，不能让某一成员的活动状态授权施放另一精确等级。护甲组需要明确用户选择或公开确认的当前选项，不应仅按最大ID选取。

`PrecombatEngine.lua` 负责缺失检查、刷新、队友与武器附魔等逻辑；`MaintenanceTracker.lua` 和 `RedundancyFilter.lua` 负责部分维护状态与冗余判断。`SelfAuras.lua` 只是“重复施放可能多余”的分类，不是“应该自动施放”的目录。

## 推荐算法及已识别限制

1. `BlizzardAPI/SpellQuery.lua` 从动作条、已学法术书及可插入循环项组装Forever池。等级链优先动作条等级，再回退最高已学等级。
2. `RotationImport.lua` 根据天赋树投入点数选择循环；不可读时回退默认树，树名匹配依赖名称转换。TEF必须改为关键天赋实际等级和显式覆盖。
3. `SpellQueue.lua` 分触发提升、普通、降级候选；不可用技能可能仍显示在队尾。显示序列不是未来施法结果预测，更不是输入许可。
4. 条件未知时多个路径不阻断；可用性和冷却查询失败可放行。不能将这些默认值移入TEF。
5. `RotationImport.BuildLookup` 每个上下文按技能ID保留首条记录。同技能后续无条件填充分支可能被首条条件遮蔽；转换必须保留逐行规则，不能按ID折叠。
6. `DotTracker.lua` 可用自身成功施法及预设时间暂时推断持续效果；成功不证明光环命中或持续存在。
7. `BlizzardAPI/CooldownTracking.lua` 使用GCD及61304预测下一次就绪，不符合TEF资格契约。
8. `UI/CastInterruptTracker.lua` 结合事件、施法条和API判断打断；未知可放行。Secret直接驱动透明度仅是显示，不产生公开可打断真值。
9. 原始代码注释中的客户端验证陈述属于上游声明，本次没有复现实测；文件记录的生成构建也不能证明当前无限版同ID同语义。
