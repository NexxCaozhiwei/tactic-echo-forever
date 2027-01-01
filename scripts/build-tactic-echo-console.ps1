param([string]$PythonExe = '', [string]$OutputDirectory = '')
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$lab=$repo
$python=if ($PythonExe) { $PythonExe } else { Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe' }
# 固定产物路径：便于桌面快捷方式长期有效。
# 正式版固定为 dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe，每次构建覆盖同一目录，不再用时间戳。
$output=if ($OutputDirectory) { $OutputDirectory } else { Join-Path $repo 'dist/tactic-echo-console' }
$build=Join-Path $repo 'build/tek-next-qt-workbench'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到 Qt 独立环境。' }
& $python -c "import windows_capture"
if ($LASTEXITCODE -ne 0) { throw '未找到WGC运行依赖；请执行 python -m pip install -r ./requirements-wgc.txt' }
$previousPythonPath=$env:PYTHONPATH
try {
    $env:PYTHONPATH=if ($previousPythonPath) { "$repo;$previousPythonPath" } else { $repo }
    & $python -m pytest (Join-Path $lab 'tests/test_qt_workspace.py') (Join-Path $lab 'tests/test_qt_software_services.py') (Join-Path $lab 'tests/test_wgc_matrix_capture.py') (Join-Path $lab 'tests/test_attack_default_icon.py') (Join-Path $lab 'tests/test_casc_resources.py') (Join-Path $lab 'tests/test_resource_mapping_persistence.py') (Join-Path $lab 'tests/test_resource_sync_lifecycle.py') (Join-Path $lab 'tests/test_data_root_migration.py') -q
} finally {
    $env:PYTHONPATH=$previousPythonPath
}
if ($LASTEXITCODE -ne 0) { throw 'Qt 回归失败。' }
# windows_capture 2.0.1 顶层 import cv2 会把 125 MB OpenCV 拉入产物；业务路径只用
# frame.frame_buffer（numpy）与 windows_capture.pyd，从未调用 save_as_image()。
# 构建期生成两行延迟导入的隔离供应目录，只提供给 PyInstaller，不改动本机 venv。
$vendor=Join-Path $build 'wgc-vendor'
& $python (Join-Path $lab 'tactic_echo_console/prepare_wgc_vendor.py') --target $vendor
if ($LASTEXITCODE -ne 0) { throw 'WGC 精简供应目录生成失败。' }
$previousVendor=$env:TEF_WGC_VENDOR
$env:TEF_WGC_VENDOR=$vendor
$stage=Join-Path $build 'onefile-dist'
try {
    & $python -m PyInstaller --noconfirm --clean --distpath $stage --workpath (Join-Path $build 'work') (Join-Path $lab 'tactic_echo_console/qt_workbench_onefile.spec')
} finally {
    $env:TEF_WGC_VENDOR=$previousVendor
}
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台构建失败。' }
$singleExe=Join-Path $stage 'Tactic Echo Console.exe'
if (-not (Test-Path -LiteralPath $singleExe)) { throw '未生成单文件工作台 EXE。' }
$fixedDir=Join-Path $output 'Tactic Echo Console'
New-Item -ItemType Directory -Force -Path $fixedDir | Out-Null
# 从旧 onedir 产物重建时移除 _internal，避免固定路径下残留 283 MB 的旧依赖目录。
$oldInternal=Join-Path $fixedDir '_internal'
if (Test-Path -LiteralPath $oldInternal) { Remove-Item -LiteralPath $oldInternal -Recurse -Force }
Copy-Item -LiteralPath $singleExe -Destination (Join-Path $fixedDir 'Tactic Echo Console.exe') -Force
$exe=Join-Path $fixedDir 'Tactic Echo Console.exe'
$cascSource=Join-Path $repo 'build/casc-console-v1.0.240'
if (-not (Test-Path -LiteralPath (Join-Path $cascSource 'CASCConsole.exe'))) {
    throw '缺少随附资源工具：请将 CASCConsole 1.0.240 完整解压到 build/casc-console-v1.0.240 后重建。'
}
$cascTarget=Join-Path $fixedDir 'tools/CASCConsole'
New-Item -ItemType Directory -Force -Path $cascTarget | Out-Null
Get-ChildItem -LiteralPath $cascSource -File | Where-Object { $_.Extension -in '.exe','.dll','.config' -or $_.Name -match '^(LICENSE|NOTICE|COPYING)' } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $cascTarget -Force
}
# 构建期写入版本信息（OBS-03）：冻结 EXE 不含 .git，运行时只读同目录 build_info.json。
# build_info 含 EXE 自身 SHA256，因此必须作为 sidecar 放在同目录，不能内嵌。
& $python (Join-Path $lab 'tactic_echo_console/write_build_info.py') --repo $repo --exe $exe --version-file (Join-Path $repo 'VERSION') --capture-backend 'wgc'
if ($LASTEXITCODE -ne 0) { throw '构建信息写入失败。' }
& $python -c "import subprocess,sys; subprocess.run([sys.argv[1],'--smoke-test'],check=True,timeout=60)" $exe
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台启动检查失败。' }
Write-Host "Qt 工作台单文件候选：$exe"
# 固定路径产物：构建成功后清理历史遗留的时间戳产物（tactic-echo-console-<时间戳>）
# 与散落日志，只保留固定的 dist/tactic-echo-console/。严格匹配 tactic-echo-console-*，绝不触碰 dist/tef
# 归档产物与 deployment-backups。清理失败（如批量删除保护）仅告警，不影响已成功的构建。
$distRoot=Join-Path $repo 'dist'
$currentFull=[System.IO.Path]::GetFullPath($output)
if (Test-Path -LiteralPath $distRoot) {
    try {
        $oldBuilds=Get-ChildItem -LiteralPath $distRoot -Directory | Where-Object { $_.Name -like 'tactic-echo-console-*' -and $_.FullName -ne $currentFull }
        foreach ($old in $oldBuilds) {
            Write-Host "清理历史时间戳产物：$($old.FullName)"
            Remove-Item -LiteralPath $old.FullName -Recurse -Force
        }
        Get-ChildItem -LiteralPath $distRoot -File | Where-Object { $_.Name -like 'tactic-echo-console-*build.log' -or $_.Name -like 'qt-build-*.log' } | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force }
    } catch {
        Write-Host "警告：历史产物清理未完成（$($_.Exception.Message)）；可稍后手动清理 dist/tactic-echo-console-*。"
    }
}
# 构建与冒烟均已成功；清理失败不应影响退出码。
exit 0
