$ErrorActionPreference = 'Stop'
$lab = $PSScriptRoot
$repo = Split-Path -Parent (Split-Path -Parent $lab)
$python = Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到独立 Qt Python 环境；请先构建 TEK Next Qt 工作台环境。' }
& $python -c "import windows_capture, cv2, numpy"
if ($LASTEXITCODE -ne 0) { throw '缺少WGC预览依赖；执行 python -m pip install -r experiments/tef-next-mvp/requirements-wgc.txt' }
& $python (Join-Path $lab 'tek_next/qt_prototype/wgc_preview.py')
if ($LASTEXITCODE -ne 0) { throw 'WGC预览程序异常退出。' }
