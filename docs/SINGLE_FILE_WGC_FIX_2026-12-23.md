# 单文件工作台 Windows 图形捕获失效修复与实机验证（2026-12-23）

## 现象

2026-12-23 构建并交付的 43MB 精简单文件工作台（onefile）启动后能发现游戏窗口，但 Format 10 公开观察一直不产出有效帧。运行日志 `tef-lab-20261223-135444-27c4581b.jsonl` 记录：

- `capture_backend` 为 `wgc`；
- 找到 `Wow.exe` 窗口（1920×1080）后写入 `format10_quality`：`status=INVALID`、`reason=WgcCaptureError`、`backend=wgc`；
- 随后没有 `format10_public_state` 事件。

同一次构建的 PyInstaller 日志 `build/onefile-build-debug.log` 中还有一条告警：`ERROR: Hidden import 'windows_capture.windows_capture' not found`。

## 根因

远端提交 `0c9e7c6`（43MB 单文件精简构建）通过 `tek_next/prepare_wgc_vendor.py` 生成隔离供应目录，从 `windows_capture` 包中剔除顶层 `import cv2` 以去掉约 125MB 的 OpenCV。原脚本把 `__init__.py` 与 `windows_capture.pyd` **平铺**在供应根目录 `build/tek-next-qt-workbench/wgc-vendor/` 下。

PyInstaller 在单文件打包时把平铺的 `windows_capture.pyd` 识别为**顶层扩展模块**，运行时解压为 `%TEMP%\_MEI152162\windows_capture.pyd`，遮蔽了 PYZ 中的 `windows_capture` 包。该 pyd 只导出 `NativeWindowsCapture` 等底层类，不导出 `__init__.py` 包装的 `WindowsCapture`。

因此运行 `tek_next/wgc_matrix_capture.py` 的 `from windows_capture import WindowsCapture` 时导入失败，异常被 `set_target()` 捕获并统一记成 `WgcCaptureError`，日志中只留下异常类名，不显示底层导入错误。

离线验证证据（对 `%TEMP%\_MEI152162` 直接检查）：

```text
OK windows_capture -> ...\_MEI152162\windows_capture.pyd  WindowsCapture=False
FAIL windows_capture.windows_capture ModuleNotFoundError: 'windows_capture' is not a package
```

## 修复

只改构建期供应目录布局，不改捕获业务调用链、不改输入门禁：

- `tek_next/prepare_wgc_vendor.py`：在供应根下建立 `windows_capture/` 包目录，把补丁后的 `__init__.py` 与 `windows_capture.pyd` 一起放进该目录；仍保留对 3 个 `cv2` 补丁点数量的严格校验，上游结构变化直接失败而不静默生成不可靠副本。
- `tests/test_wgc_matrix_capture.py`：新增 `test_wgc_vendor_keeps_windows_capture_package_layout`，断言供应目录存在 `windows_capture/__init__.py` 与 `windows_capture/windows_capture.pyd`、根目录不存在平铺文件、顶层 `import cv2` 已移除且 `from .windows_capture import` 保留。

本地供应目录验证结果：

```text
module: ...\wgc-vendor\windows_capture\__init__.py
import OK: <class 'windows_capture.WindowsCapture'>
```

## 构建与实机验证

按项目约定关闭旧实验版进程（仅 `dist/tef-qt` 下两个进程），重命名旧产物和工作目录以避开批量删除保护后重新构建：

- 构建脚本内 Qt 回归 **184 passed**；PyInstaller 不再报 `Hidden import 'windows_capture.windows_capture' not found`；`--smoke-test` 通过。
- 产物：`dist/tef-qt/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，42,261,686 字节，SHA-256 `bedb1d004ebfb19bbe722fcd515831bd3ff0f4147758d7d7cf17b1e9211597eb`；同目录 `build_info.json` 与 `tools/CASCConsole` 完整。
- 运行时 `%TEMP%\_MEI182882\windows_capture\windows_capture.pyd` 位于包目录内，包结构正确。

重新启动新版后，日志 `tef-lab-20261223-140723-d2419e69.jsonl` 实测：

- `capture_backend=wgc`；
- `format10_quality` 依次为启动首帧前的 `STALE`（`WGC未产生新帧；尚未收到首帧`）、`WAITING`，随后稳定为 `OBSERVING`，原因为 `Format 10 · 会话 1535896226 · 序号 7234 · 代次 1 · VALID · 公开观察有效；输入仍须通过技能资格和输入保护门禁`；
- `format10_public_state` 累计 **45 条**，包含职业／等级、动作目录公开资格、CDM 观察、配置观察、生命和资源观察、施法观察、游戏派发控制等公开字段；
- `WgcCaptureError` **0 次**。用户确认测试通过。

## 边界与说明

- 本次修复仅解决单文件打包下的 Windows 图形捕获导入链，未改变 Format 10 协议、策略条件、输入门禁或实机派发语义；`OBSERVING / VALID` 表示公开观察有效，不代表已授权自动输入或完成施法成功验收。
- 冻结 EXE 不含 `.git`，`build_info.json` 的 `commit` 字段记录的是构建时仓库 HEAD `0c9e7c6050174050135c88309cc03c1bf73cea3f`；本修复在提交前构建，因此产物 SHA 与后续提交对应源码一致但 `commit` 字段仍为构建时 HEAD。
- 同日游戏端插件 `TEF_Format10_Probe` 已按提交 `0c9e7c6` 补齐 `Format10ActionIcons.lua` 并更新 `RuntimeControls.lua`、`Probe.lua`，TOC 声明的 34 个文件经 `scripts/verify_format10_deployment.py --game-root "D:\Games\World of Warcraft\_forever_"` 校验缺失 0、内容不一致 0；覆盖前旧文件留有 `.bak-20261223-134746`。
- 回退方式：`git revert` 本修复提交后按 `build-tek-next-qt-workbench.ps1` 重建，或在本地还原 `prepare_wgc_vendor.py` 的平铺布局（会复现本次 `WgcCaptureError`）；正式 TEF/TEK、正式工作区与正式产物均未触碰。
