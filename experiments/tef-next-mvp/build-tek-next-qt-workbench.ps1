param([string]$PythonExe = '', [string]$OutputDirectory = '')
$ErrorActionPreference='Stop'
$lab=$PSScriptRoot
$repo=Split-Path -Parent (Split-Path -Parent $lab)
$python=if ($PythonExe) { $PythonExe } else { Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe' }
$output=if ($OutputDirectory) { $OutputDirectory } else { Join-Path $repo 'dist/tek-next-qt-workbench' }
$build=Join-Path $repo 'build/tek-next-qt-workbench'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到 Qt 独立环境。' }
& $python -m pytest (Join-Path $lab 'tests/test_qt_workspace.py') (Join-Path $lab 'tests/test_qt_prototype.py') -q
if ($LASTEXITCODE -ne 0) { throw 'Qt 回归失败。' }
& $python -m PyInstaller --noconfirm --clean --onedir --windowed --name TEK-Next-Qt-Workbench --distpath $output --workpath (Join-Path $build 'work') --specpath $build --paths (Join-Path $lab 'tek_next') --paths (Join-Path $lab 'tek_lab') (Join-Path $lab 'tek_next/qt_workbench.py')
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台构建失败。' }
$exe=Join-Path $output 'TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe'
& $python -c "import subprocess,sys; subprocess.run([sys.argv[1],'--smoke-test'],check=True,timeout=45)" $exe
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台启动检查失败。' }
Write-Host "Qt 工作台候选：$exe"
