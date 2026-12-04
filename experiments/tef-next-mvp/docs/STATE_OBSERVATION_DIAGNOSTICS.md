# 状态观察诊断

| 项目 | 源码证据、影响及验证建议 |
|---|---|
| 游戏刷新 | `TEF_State_Lab/Core.lua` 配置固定 0.05 秒；这是配置值，不是游戏实测间隔。应基于连续心跳记录测量实际间隔和丢帧。 |
| 采集和解析 | `tek_next/bridge.py::Observer.run` 目标循环间隔 0.020 秒，并每 5 秒记录 `sampling_stats`。本次检查期间日志曾报告均值约 30.6 毫秒、截图约 6.8 毫秒、解析约 2.3 毫秒；仅是该窗口的采样统计，不等于游戏更新或性能基线。 |
| 重复心跳 | `tek_lab/state_store.py::StateStore.accept` 比较会话与 tick，1.5 秒不变判过期；历史日志没有逐次重复计数，无法还原实际重复率。现于 `bridge.py::Observer.run` 增加无状态副作用的心跳变化与重复计数，尚待实机测量；采样间隔是观测值，并不能证明每个游戏端更新都被捕获。 |
| 分页与时效 | `tek_lab/configured_observations.py::snapshot` 和 `tek_next/maintenance_preview.py::cdm_state` 使用各自的时效判断。15 项分页期间可能有未知或过期，尚未证明是本次失败的原因；用离线时钟和日志记录逐项观测时间复现。不得放宽时效替代验证。 |
| 来源和质量 | `tek_lab/state_store.py::Field` 保存质量和来源；界面现展示质量计数、来源、协议状态和接收页数。`PUBLIC` 与 `NATIVE_VISUAL` 保持分离，诊断元数据不携带视觉原值。 |
| 数据缺口 | 旧会话日志按 `tek_lab/diagnostics.py::SessionLog.maintain` 五分钟保留策略修剪；长期完整间隔、重复心跳、配置变化及离线时期的字段新鲜度不能从现有日志推算。新增 `observation_stats` 只记录五秒窗口计数、分页数量和过期／未知数量，尚待实机验证；需要单独设计受控导出和持续采样。 |

离线测试只验证元数据和逻辑；更新间隔、丢失率及性能仍需实机测量。界面目录条目数不是完整性证明。
