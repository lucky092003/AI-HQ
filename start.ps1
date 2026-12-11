$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Install failed' }
& .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765
