# Starts the local Accenova demo with the OpenAI key, model and dollar limit set for this window only.
# Usage (from C:\Accenova):  powershell -ExecutionPolicy Bypass -File scripts\start_local.ps1
# Options: -Budget 15  -Model gpt-5.4-mini  -Port 8001  -SpentBefore 0
# The key is typed hidden and kept only in this PowerShell process; it is never written to a file.
param(
    [double]$Budget = 15,
    [string]$Model = 'gpt-5.4-mini',
    [int]$Port = 8001,
    [double]$SpentBefore = 0
)

Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not $env:OPENAI_API_KEY) {
    $secure = Read-Host 'Paste OpenAI API key (hidden)' -AsSecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $env:OPENAI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}
$env:OPENAI_MODEL = $Model
$env:OPENAI_BUDGET_USD = [string]$Budget
if ($SpentBefore -gt 0) { $env:OPENAI_SPENT_BEFORE_USD = [string]$SpentBefore }

Write-Host "Accenova on http://127.0.0.1:$Port  (model $Model, AI stops at `$$Budget)" -ForegroundColor Magenta
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
