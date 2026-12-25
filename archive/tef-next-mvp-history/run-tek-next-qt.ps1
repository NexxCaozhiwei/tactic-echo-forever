$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python=Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到 Qt 独立环境，请先按构建说明创建。' }
$exe=Join-Path $repo 'dist/tek-next-qt-workbench/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe'
if (Test-Path -LiteralPath $exe) {
    Start-Process -FilePath $exe -Wait
} else {
    # 源码回退必须显式设置 PYTHONPATH=仓库根，否则 import tek.app.app_paths 会失败。
    $previousPythonPath = $env:PYTHONPATH
    try {
        $env:PYTHONPATH = if ($previousPythonPath) { "$repo;$previousPythonPath" } else { $repo }
        & $python (Join-Path $PSScriptRoot 'tek_next/qt_workbench.py')
        if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台退出异常。' }
    } finally {
        $env:PYTHONPATH = $previousPythonPath
    }
}
