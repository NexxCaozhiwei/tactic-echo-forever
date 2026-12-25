# Format 10 距离观察页完整数据链路审查

- 审查日期：2026-12-10
- 审查对象：`experiments/tef-next-mvp` 的 Format 10 环境观察页 `page2`
- 性质：只读源码追踪 + 只读日志统计；未改用户 APL、未改正式版、未扩大自动输入、未推送远端
- 配套文档：`FORMAT10_DISTANCE_AVAILABILITY_REPORT.md`、`ADVANCED_BEHAVIOR_SEMANTICS_REVIEW.md`

## 摘要

`page2` 不是独立数据包，而是 **15 页环境观察缓存中的一页**。游戏端每帧只重新采样一页（轮播），但**每帧都把全部 15 页的当前缓存值写入 Format 10 载荷**；Python 只把非哨兵值写入 `环境观察原始页`。因此：

1. 127 帧中 23 帧有 `page2`，**不是**"104 帧没有发布该页"，而是这 104 帧的 `page2` 为 `4095` 哨兵，被观察者按设计过滤。
2. 日志中的缺失高度集中在目标关系变化之后：目标代次 `450→451` 时 `resetTarget()` 把 `0/1/2/11/12/13` 页全部置 `4095`；后续帧按目标是否公开、距离检查是否通过逐帧轮播恢复。
3. 整数键 `2` 与字符串键 `"2"` 的差异**只发生在日志／诊断包回放**：运行时是整数键，JSON 序列化后必然变成字符串键。本轮已在只读解释入口 `public_state()` 加入兼容访问器并补回归测试；产品实时状态展示不受影响。
4. `4095` 不是"距离为 4095 码"，而是"该页当前无有效公开值"，必须在 cascading 诊断中保持 UNKNOWN。

## 一、完整链路

| 阶段 | 实现位置 | 实际行为 | 身份／质量 |
| :--- | :--- | :--- | :--- |
| 游戏公开距离 API | `format10_lab/Environment.lua:67-90` | 优先 `UnitDistanceSquared("target")`，经 `issecretvalue` 确认公开且 `checked=true` 后开方，取 `floor/ceil`；>40 码编码为 `(40,62)` | 公开 API，结果编码为区间，不暴露精确 Secret 值 |
| 物品探针回退 | `Environment.lua:48-65,81-90` | 精确距离不可用时，用 `C_Item.IsItemInRange` 的多档物品探针给出区间；只接受敌对、非死亡、可攻击目标 | 公开区间估计，非精确码数 |
| 区间编码 | `Environment.lua:189-192` | `bounds(a,b)=a*64+b`，`a/b` 必须在 0～63，否则 `4095` | `4095` 是哨兵，不是数值 |
| 环境页采样 | `Environment.lua:194-224` | `page2 -> bounds(E.distance("target"))`；`page0/1/11/12/13` 依赖目标公开关系 | 每页独立公开性检查 |
| 轮播与发布 | `format10_lab/Format10Environment.lua:3-19` | 15 页 `values` 初始全为 `4095`；每次 `write()` 采样当前页、`page=(page+1)%15`，然后**把 15 页全部写入载荷** `payload[33+i*2..34+i*2]`，标记 `payload[63]=226` | 采样轮播，发布不轮播 |
| 帧循环 | `format10_lab/Probe.lua:84-99` | `OnUpdate` 累积 `dt>=0.05` 才推进一帧（约 20Hz），每帧调用 `Format10Environment.write(payload)` | 每页理论更新周期 `15×0.05=0.75s`；实测约 17.9 帧/秒 → 约 0.84s |
| 目标失效 | `Probe.lua:173-176`, `Format10Environment.lua:5-7` | `PLAYER_TARGET_CHANGED`／`PLAYER_LEAVING_WORLD` 时 `resetTarget()`，把 `0/1/2/11/12/13` 置 `4095` | 旧目标距离立即作废，不留跨目标缓存 |
| Format 10 编码 | `format10_lab/Format10Codec.lua`, `tek_lab/format10_wire.py:55` | 160×16 像素矩阵；公开字节由 `decode_frame` 还原 | 图像即载荷，无额外网络通道 |
| WGC 采集 | `tek_next/bridge.py:169,176,202-226` | 目标间隔 20ms；按客户区偏移裁切矩阵，`reader.read(...)` | `PUBLIC` 字节 + `NATIVE_VISUAL` 像素分离 |
| Python 解码 | `tek_next/format10_observer.py:108-114` | `pages={i:int.from_bytes(p[32+i*2:34+i*2],'big') for i in range(15)}`；`环境观察原始页={i:v for i,v in pages.items() if v!=4095}` | 整数键；`4095` 被过滤，不进入日志 |
| 状态快照 | `tek_lab/environment_state.py:20-21` | `values(now)` 对目标页保留 6 秒、失控页 1.5 秒 | 但 observer 每帧重建 `pages` 并打上当前 `now`，见第四节 |
| 条件解释 | `tek_next/strategy_preview.py:188-235` | `_bounds(page2)` 解出 `(low,high)`，写入 `distance` 或 `distance_low/high` | 只读 `format10_observed_conditions` |
| 条件求值 | `tek_next/maintenance_preview.py:181-195,277-284` | `distance_compare` 按开区间下界／闭区间上界比较；未知返回 `None` 并给出"公开状态未知：distance" | UNKNOWN 不等于 FALSE |
| 日志序列化 | `tek_lab/diagnostics.py:38-40` | `json.dumps` 写 JSONL；字典整数键自动变字符串键 | 回放时必须兼容 |
| 日志去重 | `tek_next/bridge.py:38-44,235-240` | `format10_log_signature` 忽略逐帧时间戳与帧身份，**只在字段签名变化时写一条** `format10_public_state` | 日志不是全量帧流 |
| 诊断包导出 | `qt_prototype/diagnostics_bundle.py` | 原样复制日志文本，不重建状态字典 | 字符串键原样保留 |

## 二、page2 发布机制

1. **是否轮播**：是，但轮播的是"重新采样哪一页"，不是"发布哪一页"。`Format10Environment.lua:15` 每次 `write()` 让 `page` 前进一模 15；第 16 帧才会重新采样 `page2`。
2. **理论频率**：游戏帧约 20Hz，15 页轮播 → 每页约 `0.75s` 更新一次。实测心跳给出的游戏帧率约 **17.9 帧/秒**，即约 `0.84s/页`。
3. **每帧是否必须包含全部页**：协议上必须包含 15 个页槽；值可以是 `4095`。观察者按设计**不记录**哨兵页，所以日志中的"页不存在"等价于"该页当前为 4095"。
4. **127 帧中 23 帧有 page2 是否符合设计**：符合。23 帧全部集中在目标代次 `450`，其余 104 帧发生在目标代次 `451～459`、`resetTarget()` 之后。
5. **104 帧属于哪一类**：见 `FORMAT10_DISTANCE_AVAILABILITY_REPORT.md` 第三节；按目标关系分为无目标 33、中立 34、目标页未知 19、敌对但距离检查未通过 18。没有一帧属于"未解码"或"日志未记录"。
6. **原始页缺失与距离未知是否混为一谈**：协议层已区分——页槽恒在、值 `4095` 表示 UNKNOWN；观察者把 `4095` 过滤掉是为了减小状态字典，条件求值仍得到 `distance=None` 的 UNKNOWN，不是 FALSE。
7. **4095 的来源**：`Format10Environment.lua:3,9,14` 初始化／重置／API 调用失败；`Environment.lua:189-192` 的 `bounds()` 参数越界；`Environment.lua:68,79-80` 目标不存在、死亡或不可攻击。处理方式是过滤 + UNKNOWN，绝不解码成距离。
8. **目标变化如何失效**：`PLAYER_TARGET_CHANGED` 同步 `resetTarget()`，目标相关 6 页立即 `4095`；下一次轮播到 `page2` 且公开距离检查通过才恢复。
9. **重复页面是否被错误过滤**：没有。观察者只过滤值 `4095`；`bridge.format10_log_signature` 会合并完全相同的连续状态，但只要 `page2` 值变化，`环境观察原始页` 就变化，必然写日志。
10. **原始数据正确而日志统计错误**：是。此前"127 帧中 104 帧缺页"的统计把"被过滤的哨兵"当成"未发布"，且只取了一个分片；全量 2859 帧中 `page2` 有效 1215 帧，敌对目标帧有效率 91.3%。

## 三、已确认缺陷与整改

### 缺陷 1：日志／诊断包回放的整数键不兼容（已修复）

- 现象：运行时 `格式10_observer.py:114` 生成 `{2: 660}`，`strategy_preview.py` 用 `pages.get(2)` 可读；`SessionLog.write` 经 `json.dumps` 后变成 `{"2":660}`，同一段代码再读得到 `None`。全量 2859 帧日志中整数键命中 **0**、字符串键命中 **1215**。
- 影响范围：**只影响离线日志回放、诊断包解释与只读条件复核**；实时路径每次都由 observer 生成整数键，产品状态展示与候选求值不受影响。
- 修复：在 `tek_next/strategy_preview.py` 新增 `_environment_page(pages,index)`，优先整数键、回退字符串键；`public_state()` 的所有环境页读取统一走该访问器。不改运行时字段结构，不改任何控制语义。
- 回归：`tests/test_format10_environment_key_compat.py`，含 JSON 往返、精确距离、哨兵/缺页 UNKNOWN、15 页全量兼容、真实日志回放。隔离环境 16 passed / 1 skipped；真实 `LOCALAPPDATA` 下 5 passed。

### 缺陷 2：环境页时间戳每帧被重置（观察语义，未改）

`format10_observer.py:112` 每帧用当前 `now` 重建全部页的时间戳，因此 `environment_state.py:21` 的 6 秒过期窗口对当前帧实际上不会触发。当前协议依靠游戏端 `resetTarget()` 与轮播保证新鲜度：页缓存最多约 0.84 秒旧，目标变化立即作废。该行为与"分批观察最多保留 6 秒"的文案并不等价，应在后续文档中明确"缓存值最多一个轮播周期旧"，而不是暗示有独立 6 秒兜底。本轮未改动该行为，避免改变显示与诊断语义。

## 四、证据边界

- 所有频率为源码约束 + 日志心跳推算，未做实机逐帧计时。
- `18` 个"敌对但 page2 缺失"帧发生在目标代次变化后 6～126 个游戏帧内；具体是 `UnitDistanceSquared` 未通过公开性检查，还是物品探针回退条件不满足，日志无法区分，需实机观察。
- 本轮未修改 Format 10 线协议、未改用户 APL、未改正式版 TEF/TEK、未扩大外部自动输入。
