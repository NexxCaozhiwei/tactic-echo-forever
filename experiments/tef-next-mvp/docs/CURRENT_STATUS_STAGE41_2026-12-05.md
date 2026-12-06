# TEF Next Stage41 当前状态与交接

日期：2026-12-05

本文件是 TEF Next 实验项目的唯一当前状态入口。其他阶段记录保留形成时的历史结论。Stage41 收口后暂停后续阶段；没有新指示前，不启动 Stage42 或更大范围施工。

## 基线与范围

- 分支：`main`；本轮基线提交：`640e29d75a3ec74ff544c01c9b60daf02e4c2359`。
- 收口开始时本地 `main` 与 `origin/main` 一致；本轮提交完成后以 GitHub `main` 为准。
- 本轮修改仅涉及 `experiments/tef-next-mvp` 的实验插件、Qt 工作台、测试和文档。不修改正式 TEF、正式 TEK 或 TEAP v3，保持 Format 10 线协议不变。
- 本机提取的 CASC 资源和程序构建产物保留在忽略目录，不进入 Git。

## Format 10 与客户端

| 项目 | 当前证据 |
| --- | --- |
| 当前协议 | Format 10；Format 9 为历史归档 |
| 矩阵 | 160×16，共2560格；每格3×3物理像素，画面480×48 |
| 客户区起点 | X=16、Y=128 |
| Forever 产品与版本 | `wowf` / `1.60.1.71309` |
| CASC 数据 | 根目录 `E:\World of Warcraft`，产品目录 `Data\wowf` |
| 身份依据 | `_forever_\.flavor.info` 标识 `wowf`；客户端程序版本为71309 |
| 易混淆信息 | 父目录 `.build.info` 中的 `wow / 12.1.7.71319` 属于另一产品，不应作为 Forever 资源缓存身份 |

Format 10 字节、基础帧、扩展区及视觉格解释见[协议规范](AP_PROTOCOL_SPEC.md)和[分区草案](FORMAT10_LAYOUT_PROPOSAL.md)。原生视觉状态保持只读，不接入外部自动输入。

## 插件部署与 Qt 候选

- 已部署插件目录：`E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`。
- 实际部署版为25个文件、清单版本 `0.1`；当前源码为29个文件。部署版和本轮源码清单哈希不同，因此本轮新增模块尚未部署。
- 本轮未在游戏内执行 `/reload`，面板和采集变化没有实机验收结论。
- Qt 候选：`dist/tek-next-qt-workbench-stage41-closure/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。
- 候选 SHA-256：`7EF6DEF15BD763EDC796A718E85EA2D607BB2B02D1D99DC7ED9F23CD3A3BD922`。PyInstaller 一目录构建及候选 `--smoke-test` 成功；未人工打开验收，没有替换或停止正式 TEK。
- 退出本轮时未发现运行中的 WoW 客户端；两个 `TEK-TEF.exe` 进程仍运行于项目 `dist\tek\TEK-TEF.exe`。

## 本轮源码完成项

1. 探针显式注册 `PLAYER_REGEN_ENABLED`，并补足脱战恢复相关重试路径。
2. Format 10 原生光环容器改为最多16个按槽复用；配置代次变化不再累积新容器。战斗中延迟安全重建；失败保持未知，可用 `/tef10probe aura retry` 请求重试。
3. 恢复光环／CDM观察配置面板及公开目录辅助；每类最多16槽，按角色暂存并显式保存。
4. Qt 工作台在公开职业有效时恢复该职业上次浏览方案；断线清除实时职业，不猜角色身份、不自动启动输入。
5. 将工作台配置导入导出操作抽到 `project_transfer.py`，保留现有方案校验和序列化逻辑。
6. 修正资源身份识别：先用 Forever 的 `.flavor.info` 和客户端程序版本，避免误用父目录 Retail Build。

源码行为不等同于游戏内确认；派发保护门禁没有降低。

## 验证结果

| 检查 | 结果 | 说明 |
| --- | --- | --- |
| 实验项目全量回归 | 873通过；25条 Pillow 弃用警告 | 离线自动化 |
| 项目根回归 | 262通过，另有23个子测试通过 | 原项目回归 |
| Qt 构建专项 | 47通过 | 工作台和原型用例 |
| Lua 5.1语法 | Lupa 2.8 的 Lua 5.1运行时解析164个文件，164通过 | 语法检查，不验证游戏API |
| 构建 | PyInstaller成功；候选 `--smoke-test` 成功 | 不证明实机派发 |
| 补丁检查 | `git diff --check` 通过 | 格式检查 |

25条警告均为 Pillow `Image.Image.getdata` 弃用提示。

### Stage39 与 Stage41 测试数量差异

历史记录分别记有 Stage39 的851项通过，以及 Stage41 的821项通过、2项跳过。收口复核时，在基线 `640e29d75a3ec74ff544c01c9b60daf02e4c2359` 临时干净工作树中，对同一实验测试目录执行收集得到866项；当前源码同一路径实测873项通过。

历史 Stage41 的823项与可复现的866项相差43项。原记录没有完整命令和测试收集清单，因此不能还原这43项的具体差异，也不猜测其原因。后续以本文件列出的测试路径和结果作为新基线。

## 尚未进行的实机验收

1. 备份并将本轮 `format10_lab` 更新至实验插件目录，游戏内执行 `/reload`。
2. 执行 `/tef10probe live`、`/tef10probe settings`、`/tef10probe obsui`，检查连接、新增／编辑／保存／重载及角色隔离。
3. 验证已知光环和 CDM 的存在、消失、未知状态，以及多次配置变化后的容器复用与恢复。
4. 启动 Qt 候选检查职业识别、方案恢复、策略编辑、拖拽、保存、分享码、AP 展示和 HUD。
5. 在安全场景检查派发保护门禁，并进行30分钟只读观察。

本轮无新重载后的游戏截图或日志；以上均未标为通过。后续需要真实客户端证据，不能用构建或离线回归替代。

## 本地 CASC 图标 POC

提取、转换、AssetService 缓存读取结果与限制见[CASC 本地图标资源 POC](CASC_ASSET_POC_2026-12-05.md)。资源仅留在本机。

## 后续暂停边界

Stage41 收口后等待用户决定下一阶段。不得自动扩展完整 APL／技能组生命周期、Format 10 线协议、自动派发范围或大型界面；正式 TEF、正式 TEK、Format 9 归档和 TEAP v3 保持不变。
