$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
$candidates = @()
if (Test-Path -LiteralPath '.runtime\python\python.exe') {
    $candidates += (Resolve-Path -LiteralPath '.runtime\python\python.exe').Path
}
if (Test-Path -LiteralPath '.venv\Scripts\python.exe') {
    $candidates += (Resolve-Path -LiteralPath '.venv\Scripts\python.exe').Path
}
foreach ($name in 'py.exe','python.exe') {
    $tool = Get-Command $name -ErrorAction SilentlyContinue
    if ($tool -and $tool.Source -notlike '*\Microsoft\WindowsApps\python.exe') {
        $candidates += $tool.Source
    }
}
# Also recognize a locally installed Codex runtime with the required libraries.
$nodeTool = Get-Command node.exe -ErrorAction SilentlyContinue
if ($nodeTool) {
    $deps = Split-Path (Split-Path (Split-Path $nodeTool.Source))
    $candidates += Join-Path $deps 'python\python.exe'
}
try {
    $runtime = Get-AppxPackage -Name '*CodexPrimaryRuntime*' -ErrorAction Stop | Select-Object -First 1
} catch {
    $runtime = $null
}
if ($runtime) {
    $candidates += Join-Path $runtime.InstallLocation 'dependencies\python\python.exe'
}
$probe = 'import sys,openpyxl,reportlab; assert sys.version_info >= (3,11)'
if ((Get-Content -Raw VERSION).Trim() -ne '0.1.0') { $probe += '; import pypdf, pypdfium2' }
foreach ($candidate in ($candidates | Select-Object -Unique)) {
    if (Test-Path -LiteralPath $candidate) {
        try {
            & $candidate -c $probe 2>$null
            $ready = ($LASTEXITCODE -eq 0)
        } catch {
            $ready = $false
        }
        if ($ready) {
            & $candidate app.py @args
            exit $LASTEXITCODE
        }
    }
}
Write-Host 'Install Python 3.11 or later, then run these commands from the extracted folder:'
Write-Host '  py -3 -m venv .venv'
Write-Host '  .\.venv\Scripts\python -m pip install -r requirements.txt'
Write-Host 'Then open Start.cmd again. See README.md for macOS and Linux.'
exit 1
