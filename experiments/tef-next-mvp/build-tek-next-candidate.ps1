param([string]$PythonExe = 'python', [string]$OutputDirectory = '')
$ErrorActionPreference = 'Stop'
$lab = $PSScriptRoot
$repo = Split-Path -Parent (Split-Path -Parent $lab)
$output = if ($OutputDirectory) { $OutputDirectory } else { Join-Path $repo 'dist/tek-next-candidate' }
$build = Join-Path $repo 'build/tek-next-candidate'
New-Item -ItemType Directory -Force -Path $output,$build | Out-Null
Set-Location -LiteralPath $repo
& $PythonExe -m pytest -q (Join-Path $lab 'tests')
if ($LASTEXITCODE -ne 0) { throw '实验回归失败，停止构建候选。' }
& $PythonExe -m PyInstaller --noconfirm --clean --onefile --windowed --name TEK-Next-Candidate --distpath $output --workpath (Join-Path $build 'work') --specpath $build --paths $repo --paths (Join-Path $lab 'tek_lab') --paths (Join-Path $lab 'tek_next') (Join-Path $lab 'tek_next/studio.py')
if ($LASTEXITCODE -ne 0) { throw '候选程序构建失败。' }
$exe = Join-Path $output 'TEK-Next-Candidate.exe'
& $PythonExe -c "import subprocess,sys; subprocess.run([sys.argv[1],'--smoke-test'],check=True,timeout=45)" $exe
if ($LASTEXITCODE -ne 0) { throw '候选程序启动检查失败。' }
$manifest = [ordered]@{ executable=$exe; sha256=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash; sourceCommit=(& git rev-parse HEAD); workingTreeDirty=[bool](& git status --porcelain); smokeTest='passed'; inGameVerified=$false; isolatedWorkspace='candidate-data' }
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'candidate-manifest.json') -Encoding utf8
Write-Host "候选程序：$exe"
Write-Host '候选使用独立 candidate-data 工作区，不替换稳定程序或其工作区。'
