param([string]$Project = (Get-Location).Path, [switch]$Apply)
$ErrorActionPreference = 'Stop'
$AgkitPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$Arguments = @('-m', 'agkit', '--project', $Project, 'uninstall')
if ($Apply) { $Arguments += '--apply' }
& $AgkitPython @Arguments
exit $LASTEXITCODE
