$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python=Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到 Qt 独立环境，请先按构建说明创建。' }
$exe=Join-Path $repo 'dist/tek-next-qt-workbench/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe'
if (Test-Path -LiteralPath $exe) {
    Start-Process -FilePath $exe -Wait
} else {
    & $python (Join-Path $PSScriptRoot 'tek_next/qt_workbench.py')
    if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台退出异常。' }
}
