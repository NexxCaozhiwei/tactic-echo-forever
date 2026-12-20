$ErrorActionPreference = 'Stop'

# Stable source launcher: run the Qt workbench directly from the local venv.
# No build, no _internal, no PyInstaller. Code changes apply on next launch.
# Keep this file ASCII-only so both pwsh 7 and Windows PowerShell 5.1 parse it.
# PYTHONPATH must be set to the repo root: the source entry imports the tek package.
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python = Join-Path $repo 'build/tek-next-qt-venv/Scripts/python.exe'
$entry = Join-Path $PSScriptRoot 'tek_next/qt_workbench.py'

if (-not (Test-Path -LiteralPath $python)) {
    throw 'Qt venv not found. Create build/tek-next-qt-venv first.'
}
if (-not (Test-Path -LiteralPath $entry)) {
    throw 'Qt workbench entry not found: ' + $entry
}

# Dependency self-check: fail fast before the window opens with a missing module.
& $python -c "import PySide6, windows_capture, cv2, numpy, PIL"
if ($LASTEXITCODE -ne 0) {
    throw 'Qt runtime dependencies incomplete. Check requirements-wgc.txt in venv.'
}

$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = if ($previousPythonPath) { "$repo;$previousPythonPath" } else { $repo }
    # Single-instance exclusion is handled by QtInstanceGuard in the program.
    & $python $entry @args
    if ($LASTEXITCODE -ne 0) { throw 'Qt workbench exited with code: ' + $LASTEXITCODE }
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
