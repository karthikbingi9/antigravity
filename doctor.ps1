param([string]$Project = (Get-Location).Path, [switch]$Apply)
$ErrorActionPreference = 'Stop'
$AgkitPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$Arguments = @('-m', 'agkit', '--project', $Project, 'doctor')
& $AgkitPython @Arguments
exit $LASTEXITCODE
