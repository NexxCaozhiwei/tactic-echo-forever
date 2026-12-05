param([string]$PythonExe = '', [string]$OutputDirectory = '')
$ErrorActionPreference = 'Stop'
$buildScript = Join-Path $PSScriptRoot 'build-tek-next-qt-workbench.ps1'
& $buildScript -PythonExe $PythonExe -OutputDirectory $OutputDirectory
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台构建失败。' }
