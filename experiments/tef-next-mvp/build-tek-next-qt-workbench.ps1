param([string]$PythonExe = '', [string]$OutputDirectory = '')
$ErrorActionPreference='Stop'
$lab=$PSScriptRoot
$repo=Split-Path -Parent (Split-Path -Parent $lab)
$python=if ($PythonExe) { $PythonExe } else { Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe' }
# 固定产物路径：便于桌面快捷方式长期有效（对齐正式版 dist/tek 的做法）。
# 实验版固定为 dist/tef-qt/TEK-Next-Qt-Workbench/，每次构建覆盖同一目录，不再用时间戳。
$output=if ($OutputDirectory) { $OutputDirectory } else { Join-Path $repo 'dist/tef-qt' }
$build=Join-Path $repo 'build/tek-next-qt-workbench'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到 Qt 独立环境。' }
& $python -c "import windows_capture"
if ($LASTEXITCODE -ne 0) { throw '未找到WGC运行依赖；请执行 python -m pip install -r experiments/tef-next-mvp/requirements-wgc.txt' }
$previousPythonPath=$env:PYTHONPATH
try {
    $env:PYTHONPATH=if ($previousPythonPath) { "$repo;$previousPythonPath" } else { $repo }
    & $python -m pytest (Join-Path $lab 'tests/test_qt_workspace.py') (Join-Path $lab 'tests/test_qt_prototype.py') (Join-Path $lab 'tests/test_qt_software_services.py') (Join-Path $lab 'tests/test_wgc_matrix_capture.py') (Join-Path $lab 'tests/test_attack_default_icon.py') (Join-Path $lab 'tests/test_casc_resources.py') (Join-Path $lab 'tests/test_resource_mapping_persistence.py') (Join-Path $lab 'tests/test_resource_sync_lifecycle.py') -q
} finally {
    $env:PYTHONPATH=$previousPythonPath
}
if ($LASTEXITCODE -ne 0) { throw 'Qt 回归失败。' }
# 将最近一次已缓存的 build 图标包随构建内置，新安装可从内置包继承真实 PNG，避免首次全量同步。
$bundledArg = ''
$wowfCache = Join-Path $repo 'local-data/resource-cache/wowf'
if (Test-Path -LiteralPath $wowfCache) {
    $latestBuild = Get-ChildItem -LiteralPath $wowfCache -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'resource-index.json') } | Sort-Object Name | Select-Object -Last 1
    if ($latestBuild) {
        $bundledArg = "--add-data=$($latestBuild.FullName);bundled-resource-cache/wowf/$($latestBuild.Name)"
    }
}
$pyinstallerArgs = @('--noconfirm','--clean','--onedir','--windowed','--icon',(Join-Path $repo 'tek/assets/tray-frieren.ico'),"--add-data=$(Join-Path $repo 'tek/assets/tray-frieren.ico');tek/assets","--add-data=$(Join-Path $repo 'tek/assets/tray-frieren.png');tek/assets")
# 攻击类默认图标(6603 自动攻击 / 5019 魔杖射击 / 75 自动射击)全部内置
foreach ($iconName in @('attack_6603_default.png','shoot_5019_default.png','auto_shot_75_default.png')) {
    $pyinstallerArgs += "--add-data=$(Join-Path $lab "assets/$iconName");experiments/tef-next-mvp/assets"
}
if ($bundledArg) { $pyinstallerArgs += $bundledArg }
$pyinstallerArgs += @('--name','TEK-Next-Qt-Workbench','--hidden-import','windows_capture','--hidden-import','windows_capture.windows_capture','--distpath',$output,'--workpath',(Join-Path $build 'work'),'--specpath',$build,'--paths',$repo,'--paths',(Join-Path $lab 'tek_next'),'--paths',(Join-Path $lab 'tek_lab'),(Join-Path $lab 'tek_next/qt_workbench.py'))
& $python -m PyInstaller @pyinstallerArgs
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台构建失败。' }
$exe=Join-Path $output 'TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe'
$cascSource=Join-Path $repo 'build/casc-console-v1.0.240'
if (-not (Test-Path -LiteralPath (Join-Path $cascSource 'CASCConsole.exe'))) {
    throw '缺少随附资源工具：请将 CASCConsole 1.0.240 完整解压到 build/casc-console-v1.0.240 后重建。'
}
$cascTarget=Join-Path (Split-Path -Parent $exe) 'tools/CASCConsole'
New-Item -ItemType Directory -Force -Path $cascTarget | Out-Null
Get-ChildItem -LiteralPath $cascSource -File | Where-Object { $_.Extension -in '.exe','.dll','.config' -or $_.Name -match '^(LICENSE|NOTICE|COPYING)' } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $cascTarget -Force
}
# 构建期写入版本信息（OBS-03）：冻结 EXE 不含 .git，运行时只读同目录 build_info.json。
& $python (Join-Path $lab 'tek_next/write_build_info.py') --repo $repo --exe $exe --version-file (Join-Path $repo 'VERSION') --capture-backend 'wgc'
if ($LASTEXITCODE -ne 0) { throw '构建信息写入失败。' }
& $python -c "import subprocess,sys; subprocess.run([sys.argv[1],'--smoke-test'],check=True,timeout=45)" $exe
if ($LASTEXITCODE -ne 0) { throw 'Qt 工作台启动检查失败。' }
Write-Host "Qt 工作台候选：$exe"
# 固定路径产物：构建成功后清理历史遗留的时间戳产物（tef-qt-<时间戳>/tef-qt-*-*）
# 与散落日志，只保留固定的 dist/tef-qt/。严格匹配 tef-qt-*，绝不触碰 dist/tek 正式产物
# 与 deployment-backups。清理失败（如批量删除保护）仅告警，不影响已成功的构建。
$distRoot=Join-Path $repo 'dist'
$currentFull=[System.IO.Path]::GetFullPath($output)
if (Test-Path -LiteralPath $distRoot) {
    try {
        $oldBuilds=Get-ChildItem -LiteralPath $distRoot -Directory | Where-Object { $_.Name -like 'tef-qt-*' -and $_.FullName -ne $currentFull }
        foreach ($old in $oldBuilds) {
            Write-Host "清理历史时间戳产物：$($old.FullName)"
            Remove-Item -LiteralPath $old.FullName -Recurse -Force
        }
        Get-ChildItem -LiteralPath $distRoot -File | Where-Object { $_.Name -like 'tef-qt-*build.log' -or $_.Name -like 'qt-build-*.log' } | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force }
    } catch {
        Write-Host "警告：历史产物清理未完成（$($_.Exception.Message)）；可稍后手动清理 dist/tef-qt-*。"
    }
}
# 构建与冒烟均已成功；清理失败不应影响退出码。
exit 0
