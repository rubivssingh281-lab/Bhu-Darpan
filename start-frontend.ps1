# Start the Bhu-Darpan frontend (Windows PowerShell)
$ErrorActionPreference = "Stop"
$venvPy = Join-Path $PSScriptRoot "Backend\.venv\Scripts\python.exe"
$pyExe = if (Test-Path $venvPy) { $venvPy } else { "python" }
Set-Location "$PSScriptRoot\Backend\webapp"

Write-Host "Starting static web server on http://localhost:8011" -ForegroundColor Green
& $pyExe -m http.server 8011

