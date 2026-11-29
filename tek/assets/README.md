# TEK图标资源

将TEK桌面图标源文件放在此目录，名称如下：

```text
tek.png
tek.ico
TEK_BLUE.png
TEK_GREY.png
TEK_RED.png
TEK_YELLOW.png
```

托盘和状态窗口使用 `tray-frieren.png`，即 32×32 的透明芙莉莲眨眼头像。托盘右下角圆点表示当前 TEK 状态。

`scripts/build-tek-exe.ps1` 将同一头像的多尺寸文件 `tray-frieren.ico` 嵌入 Windows 可执行文件。更换构建后须从托盘退出旧实例，再打开新文件。缺少托盘头像时，程序按状态使用以下旧图标，并可回退至 `tek.ico` 或 `tek.png`：

- `TEK_GREY.png`：已停止或工作进程未运行。
- `TEK_BLUE.png`：模拟运行和已就绪；没有专用绿色资源前，已就绪使用蓝色。
- `TEK_YELLOW.png`：已暂停或AwaitingStartToggle。
- `TEK_RED.png`：阻断、ErrorLocked或工作进程错误。
