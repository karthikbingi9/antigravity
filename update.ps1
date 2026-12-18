param([string]$Project = (Get-Location).Path, [switch]$Apply)
$ErrorActionPreference = 'Stop'
$AgkitPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
& $AgkitPython -m pip install --disable-pip-version-check --upgrade $PSScriptRoot
if ($LASTEXITCODE -ne 0) { throw "Package update failed" }
$Arguments = @('-m', 'agkit', '--project', $Project, 'update')
if ($Apply) { $Arguments += '--apply' }
& $AgkitPython @Arguments
exit $LASTEXITCODE
