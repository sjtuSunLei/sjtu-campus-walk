param(
    [switch]$OpenBrowser,
    [switch]$CheckOnly
)

# Keep this wrapper configuration-free. The existing backend owns DeepSeek settings.
$projectRoot = Split-Path -Parent $PSScriptRoot
$demoPython = Join-Path $projectRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $demoPython -PathType Leaf)) {
    Write-Host 'Missing backend/.venv/Scripts/python.exe. Follow LOCAL_DEMO_GUIDE.md to install dependencies.'
    exit 1
}
$demoArgs = @('-X', 'utf8', (Join-Path $PSScriptRoot 'demo_launcher.py'))
if ($OpenBrowser) { $demoArgs += '--open-browser' }
if ($CheckOnly) { $demoArgs += '--check-only' }
& $demoPython @demoArgs
exit $LASTEXITCODE
