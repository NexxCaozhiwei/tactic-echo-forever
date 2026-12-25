# Qt 工作台稳定源码启动器

## 目的与背景

PySide6、cv2、numpy、PIL 等第三方依赖已安装在仓库的 `build/tek-next-qt-venv`（约 907 MB）。此前每次改动业务代码都要用 PyInstaller 重新构建，把同一批固定依赖再复制成一份约 278 MB 的 `_internal`，并按时间戳堆出新目录；`dist` 因此累积到约 4.5 GB、11 份构建目录。

业务代码实际内嵌在 EXE 的 PYZ 中，改一行代码就要重造整包依赖，属于打包方式造成的浪费。对本机自用场景，依赖已在本机，无需重复打包。稳定源码启动器据此提供日常开发入口：直接以本机 venv 运行源码，不构建、不生成 `_internal`，改代码后下次启动即生效。

## 两条路径

| 路径 | 入口 | 用途 | 依赖 |
|---|---|---|---|
| 无控制台源码启动（日常） | 根目录 `启动TEK-Next-Qt工作台_无控制台.vbs`（双击） | 无黑框运行源码，改代码后下次启动即生效；关闭启动器不会连带结束工作台 | 本机 `build/tek-next-qt-venv` + 源码 |
| 带控制台源码启动（调试） | 根目录 `启动TEK-Next-Qt工作台.bat`（双击），或 `experiments/tef-next-mvp/run-qt-source.ps1` | 需要查看命令行输出、依赖自检报错时 | 本机 `build/tek-next-qt-venv` + 源码 |
| 独立 EXE 构建（分发） | 根目录 `一键构建TEK_QT工作台.bat`，或 `build-tek-next-qt-workbench.ps1` | 需要在未装 Python 的机器上运行，或做发布快照 | PyInstaller 打包，产出含 `_internal` 的独立目录 |

两条路径互不替代：源码启动器不读取任何打包产物，打包脚本也不修改源码启动器。原 `run-tek-next-qt.ps1` 保留兼容用途（有 EXE 时优先启动 EXE，无 EXE 时回退源码），其源码回退分支此前缺少 `PYTHONPATH`，现已补上。

## 启动器实现要点

- `run-qt-source.ps1` 显式将仓库根加入 `PYTHONPATH`。源码入口会导入 `tek.app.app_paths` 等仓库根下的包；不设置时会在 `import tek` 处报 `ModuleNotFoundError`。
- 启动前先做依赖自检（`PySide6`、`windows_capture`、`cv2`、`numpy`、`PIL`），缺模块时在窗口打开前失败。
- 单实例互斥由程序自身的 `QtInstanceGuard`（Windows 命名互斥体 `Local\TEKNextQtWorkbenchV1`）处理，启动器不重复加锁。
- 两个脚本文件均为纯 ASCII、无 BOM，PowerShell 7 与 Windows PowerShell 5.1 都能解析。`.bat` 入口优先调用 `pwsh`，不可用时回退 `powershell`。
- 无控制台入口 `启动TEK-Next-Qt工作台_无控制台.vbs` 为纯 ASCII、CRLF，以 `WScript.ScriptFullName` 定位仓库根，调用 `pythonw.exe` 运行 `tek_next/qt_workbench_launcher.py`（窗口样式 0、不等待），双击无 cmd 窗口；命令行参数透传到工作台入口。启动器负责设置 `PYTHONPATH`、依赖自检、把 stdout/stderr 重定向到 `build/tek-next-qt-launcher.log`（每次启动覆盖），并在自检或启动异常时弹窗提示。单实例互斥仍由 `QtInstanceGuard` 处理。
- 源码运行时资源路径由 `resource_path()` 在 `sys.frozen=False` 分支解析到仓库根，与打包时的 `_MEIPASS` 分支不同；两条路径各自独立。
- 数据目录为 `%LOCALAPPDATA%/TEKNextQtWorkspace`，与正式 TEK 的 `TacticEchoForever` 隔离，源码运行不会读写正式 TEK 配置。

## 验证与边界

- 已验证：venv 直接运行源码的 `--smoke-test` 退出码 0；`run-qt-source.ps1 --smoke-test` 退出码 0；`qt_workbench_launcher.py --smoke-test` 在 `python.exe` 与 `pythonw.exe` 下均退出码 0；Qt 定向回归 131 项通过；`git diff --check` 通过。
- 未验证：真实桌面双击后的 GUI 交互（`--smoke-test` 使用 offscreen 平台）、游戏内实时观察与派发、SendInput 实机效果。冒烟与离线回归不代表实机验收。
- 使用源码启动器前，须先按 `QT_BUILD_GUIDE.md` 环境章节创建 venv 并安装依赖；依赖不完整时启动器会直接报错并退出。
