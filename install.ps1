param([string]$Project = (Get-Location).Path, [ValidateSet('minimal','standard','full')][string]$Profile = 'standard')
$ErrorActionPreference = 'Stop'
& python -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required' }
& python -m venv "$PSScriptRoot/.venv"
if ($LASTEXITCODE -ne 0) { throw 'venv creation failed' }
$AgkitPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
& $AgkitPython -m pip install --disable-pip-version-check $PSScriptRoot tzdata
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed' }
& $AgkitPython -m agkit --project $Project doctor
if ($LASTEXITCODE -ne 0) { throw 'Diagnostics failed' }
& $AgkitPython -m agkit --project $Project install --profile $Profile --apply
if ($LASTEXITCODE -ne 0) { throw 'Skill installation failed' }
& $AgkitPython -m agkit --project $Project validate
exit $LASTEXITCODE
