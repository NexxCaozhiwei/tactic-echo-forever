# 原版运行架构差异

| 区域 | 源码证据、影响与验证建议 |
|---|---|
| 运行意图 | 原版 `Tactic Echo Forever/Runtime.lua` 维护运行意图、精确起始和回执；实验 `tek_next/maintenance_dispatch.py::SingleAttempt` 仅法师增益单次且发送后锁定。离线用假输入器比较启动、停止和阻断，不能视为等效。 |
| APL | 原版 `APL/Engine.lua`、`APL/Custom.lua` 和条件模块维护完整运行策略；实验 `maintenance_preview.py::evaluate_row` 已扩展条件并通过部分原 Lua 离线差分，但实际观察来源及持续执行尚未完整接入。具体覆盖与限制见[原版策略条件离线对照](STRATEGY_DIFFERENTIAL_2026-12-04.md)。 |
| 技能组 | 原版 `SkillGroups.lua` 维护步数、轮次和精确成功推进；实验单次执行禁止组条目。原版 Lua 模拟不能证明实验已实现技能组；应构造同输入回放并核对状态迁移。 |
| 协议与输入 | 原版 `tek/src/engine.py` 接收正式请求并进行新鲜度、输入保护与派发；实验 `bridge.py` 仅接收 Format 9 观察，事件不携带请求关联身份。不得把同技能事件直接视为精确回执，也不接入正式派发链。 |
| 宏和物品 | 实验工作台保留导入与编辑；`maintenance_dispatch.py::choose` 当前只接受直接技能动作。保留数据不等于可执行；复现时导入包含宏及物品的方案，检查信息不丢失且执行保持阻断。 |

现有离线测试使用假输入器；完整行为等价、失败恢复、目标切换和游戏联动仍未验收。
