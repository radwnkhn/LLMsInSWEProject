[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
$next = Join-Path $frontend 'node_modules/next/dist/bin/next'
$node = (Get-Command node.exe).Source

foreach ($file in @($python, $next, (Join-Path $backend '.env'))) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing prerequisite $file" }
}

foreach ($port in @(8000, 3000)) {
    $probe = [System.Net.Sockets.TcpClient]::new()
    try { $probe.Connect('127.0.0.1', $port) }
    catch [System.Net.Sockets.SocketException] { }
    finally { $occupied = $probe.Connected; $probe.Dispose() }
    if ($occupied) { throw "Port $port is already in use. Stop the existing server before starting Alibi." }
}

Push-Location -LiteralPath $backend
try {
    @'
from pathlib import Path
from app.config import REQUIRED_ENV_VARS, load_dotenv, load_settings
import os

load_dotenv()
missing = [key for key in (*REQUIRED_ENV_VARS, 'POSE_MODEL_PATH') if not os.getenv(key, '').strip()]
if missing:
    raise SystemExit('Missing real-mode settings: ' + ', '.join(missing))
if os.environ['LLM_PROVIDER'].strip().lower() not in ('claude', 'gemini', 'openai'):
    raise SystemExit('LLM_PROVIDER must be claude, gemini, or openai.')
settings = load_settings()
if not Path(settings.pose_model_path).is_file():
    raise SystemExit('The MediaPipe task file configured by POSE_MODEL_PATH is missing.')
print('Real-mode configuration is present. Coaching provider:', settings.llm_provider)
'@ | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Real-mode configuration check failed.' }
} finally { Pop-Location }

$logDir = Join-Path $backend ('.pytest_cache/alibi-local/real-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$environment = @{
    ALIBI_TEST_MODE = '0'
    CORS_ORIGINS = 'http://localhost:3000,http://127.0.0.1:3000'
    NEXT_PUBLIC_API_URL = 'http://127.0.0.1:8000'
}
$previous = @{}
try {
    foreach ($name in $environment.Keys) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $environment[$name], 'Process')
    }
    $api = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','app.asgi:app','--host','127.0.0.1','--port','8000') `
        -WorkingDirectory $backend -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDir 'backend.out.log') `
        -RedirectStandardError (Join-Path $logDir 'backend.err.log')
    $web = Start-Process -FilePath $node -ArgumentList @('node_modules/next/dist/bin/next','dev','--hostname','127.0.0.1','--port','3000') `
        -WorkingDirectory $frontend -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDir 'frontend.out.log') `
        -RedirectStandardError (Join-Path $logDir 'frontend.err.log')
} finally {
    foreach ($name in $previous.Keys) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
}

Write-Output "Started FastAPI ($($api.Id)) and Next.js ($($web.Id))."
Write-Output 'App: http://localhost:3000/login'
Write-Output 'API health: http://127.0.0.1:8000/health'
Write-Output "Local logs: $logDir"
