param([string]$PythonExe = "python")
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repo
$lab = Join-Path $repo "experiments/tef-next-mvp"
$output = Join-Path $repo "dist/tek"
$build = Join-Path $repo "build/tef-next-mvp"
New-Item -ItemType Directory -Force -Path $output,$build | Out-Null
$exe = Join-Path $output "TEF-Next-MVP.exe"
if (Test-Path -LiteralPath $exe) {
    $stream = $null
    try {
        $stream = [IO.File]::Open($exe, 'Open', 'ReadWrite', 'None')
    } catch {
        throw "实验程序正在使用，请退出后重新构建：$exe"
    } finally {
        if ($stream) { $stream.Dispose() }
    }
}
& $PythonExe -m pytest -q "$lab/tests"
if ($LASTEXITCODE -ne 0) { throw "实验测试失败，停止构建。" }
& $PythonExe -m PyInstaller --noconfirm --clean --onefile --windowed --name TEF-Next-MVP --distpath $output --workpath "$build/work" --specpath $build --paths "$lab/tek_lab" "$lab/tek_lab/main.py"
if ($LASTEXITCODE -ne 0) { throw "EXE 构建失败。" }
# 用子进程等待单文件解包及界面关闭，设置超时避免构建无限挂起。
& $PythonExe -c "import subprocess,sys; subprocess.run([sys.argv[1],'--smoke-test'],check=True,timeout=45)" $exe
if ($LASTEXITCODE -ne 0) { throw "EXE 启动检查失败。" }
$launcher = "@echo off`r`ncd /d `"%~dp0`"`r`nstart `"`" `"%~dp0TEF-Next-MVP.exe`"`r`n"
[IO.File]::WriteAllText((Join-Path $output "启动MVP颜色观察.cmd"), $launcher, [Text.Encoding]::ASCII)
$manifest = [ordered]@{
    project = "TEF-Next-MVP"
    protocolVersion = 5
    builtAt = (Get-Date).ToUniversalTime().ToString("o")
    sourceCommit = (& git rev-parse HEAD)
    workingTreeDirty = [bool](& git status --porcelain)
    executable = $exe
    sha256 = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
    smokeTest = "passed"
    inGameVerified = $false
}
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output "TEF-Next-MVP-build-manifest.json") -Encoding utf8
Write-Host "实验程序构建完成：$exe"
Write-Host "日志目录：$(Join-Path $output 'tef-next-mvp-data')"
