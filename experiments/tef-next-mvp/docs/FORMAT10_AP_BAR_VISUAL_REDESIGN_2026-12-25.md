# Format 10 AP 信号框美化与交互改造（2026-12-25）

## 目标与边界

本次仅改造独立实验 `experiments/tef-next-mvp` 的 Format 10 游戏端探针与桌面端只读解码，不修改正式 TEF、正式 TEK 或 TEAP v3。AP 帧仍只输出公开观察信号，颜色不授予输入资格，也不放宽身份、新鲜度、前台、物理输入保护与精确回执门禁。

界面目标依据 [TEF UI/UX 开发与验收标准](../../../docs/UI_UX_STANDARD.md)：颜色仅表达语义且不作为唯一信息载体；关键状态需在灰度或色觉差异下仍可辨认；必要边框与相邻颜色保持可辨识对比；不新增闪烁、循环动画或全局按键拦截。

## 改造内容

### 1. 多色相配色

- 公开字节调色板由原绿色系改为四个色相族（青绿、宝蓝、紫红、琥珀），按零基字节高 2 位分族，每族 64 值由低 3 位控制红、次 3 位控制绿，步长 12。定义集中在 `tek_lab/format10_palette.py` 的 `FAMILIES`／`base_color()` 与 `format10_lab/Format10Codec.lua` 的 `M.FAMILIES`／`M.color()`，跨语言测试逐项比对 256 值。
- 视觉语义色集中在 `Format10Codec.lua` 的 `M.VISUAL` 与 `format10_palette.py` 的 `VISUAL`，由 `Format10Aura.lua`、`Format10Arcane.lua`、`Format10Casts.lua`、`Format10Actions.lua`、`Format10CDM.lua`、`Format10Resources.lua` 共同引用：
  - `matched`：亮绿 `(45,225,120)`，表示真／匹配／施法／就绪；
  - `unmatched`：亮橙 `(250,145,35)`，表示假／未匹配／空闲；
  - `unknown`：中性灰 `(128,132,138)`；
  - `channel`：亮紫 `(185,85,235)`，表示引导。
- 生命／资源／法力五档与目标生命十档使用独立色阶 `RESOURCE_BANDS`（红→橙→黄→绿→蓝渐变），与公开字节调色板分离；桌面端 `format10_observer.py` 的 `resource_band()` 同步改读该表，来源仍为 `NATIVE_VISUAL`／`OBSERVATION_ONLY`。
- CDM 原生布尔绿／红（`CDM_VISUAL`）沿用客户端曲线输出，未改色，也不套用光环等状态的调色。

### 2. 位置迁移

- AP 矩阵原点由客户区 `(16,128)` 物理像素改为 `(20,20)`，格宽仍为 1 物理像素（160×16 物理像素）。
- `tek_lab/layout.py` 新增 `FORMAT10_X, FORMAT10_Y = 20, 20`，`tek_next/bridge.py` 的 Format 10 采集改用该常量；格式 4／格式 9 的历史 `MATRIX_X, MATRIX_Y, MATRIX_CELL = 16, 128, 3` 保持不变，不破坏旧格式契约。

### 3. 启停与设置并入 AP 信号框

- 移除原独立 `TEF10DispatchHUD`（含【启停】【设置】按钮、拖动与锁定）、`RuntimeControls` 中的 HUD 偏好读写与 `runtime hud` 命令，以及设置页的 HUD 显示／锁定／复位控件；旧存档 `db.dispatchHUD` 字段保留不改写。
- AP 信号框启用鼠标，且仅响应公开确认的 Ctrl 修饰组合（`ctrlConfirmed()`：`IsControlKeyDown()` 必须通过 `issecretvalue` 判定为公开 `true`，未知、Secret 或接口缺失一律阻断），防止普通点击误触：
  - `Ctrl+左键` 切换启停，沿用原 `startFromHUD()`／`stopFromHUD()` 的门禁逻辑；默认开启（`intent=true`、`gate=1`），第一次 `Ctrl+左键` 关闭门禁（`intent=false`、`gate=0`），再次 `Ctrl+左键` 启动。
  - `Ctrl+右键` 打开运行设置页 `RuntimeControls.openPanel()`；观察设置仍可通过 `/tef10probe settings`、`obsui` 进入。
- 同一日按用户要求调增 Qt HUD 主技能图标键位提示：`KEYCAP_FONT_SIZE` 由 8 增至 11、`KEYCAP_HEIGHT` 由 16 增至 20，黑色双层阴影偏移由 1 增至 2 且透明度由 210 增至 235；仅改绘制样式，不改键位缩写、绑定或输入链。
- 外框位于 160×16 采样区外侧，由 4 条宽度 1 物理像素的 `BORDER` 纹理构成，不覆盖公开格或视觉格采样。外框在既有 0.05 秒心跳中按状态更新，不新增定时器：
  - `intent=true` 且 `gate=1`：鲜绿 `(0,1,0.25)`，已放行；
  - `intent=true` 且 `gate=2`：琥珀 `(1,0.65,0)`，已启动等待战斗；
  - `intent=false` 或 `gate=0`：灰 `(0.45,0.45,0.45)`，门禁关闭。

## 验证与边界

- 跨语言调色板逐值一致（`tests/test_format10_palette_parity.py`）、256 值在两种显示变换（gamma 1.0／1.2）与容差 ±2 下唯一可解码、视觉色与资源色阶互不冲突（`tests/test_format10_palette.py`、`tests/test_format10_observer.py`）。
- AP 条几何、Ctrl 修饰门禁（无 Ctrl／Secret 阻断）、左右键行为、鲜绿／琥珀／灰三态与外框隔离由 `tests/test_format10_ap_bar.py` 在真实 Lua 5.1 环境验证；Qt HUD 键位提示字号与阴影由 `tests/test_hud_interactions.py` 验证；固定坐标由 `tests/test_fixed_layout.py`、`tests/test_wgc_matrix_capture.py` 验证。
- **实机结论尚未验证**：游戏客户端 Gamma、色彩管理、HDR、DPI、遮挡、抗锯齿下的像素可辨识性，以及游戏内实际点击与外框显示，均需游戏内 `/reload` 后人工核对；离线回归与部署哈希一致不证明实机派发或显示成功。
