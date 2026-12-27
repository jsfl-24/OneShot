# Run with .\tests\test_dev_scripts.ps1. Neither uv nor child processes are started.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$embedding = Join-Path $root 'services/embedding-service'
$llm = Join-Path $root 'services/llm-service'
$setup = Join-Path $root 'scripts/setup.ps1'
$launcher = Join-Path $root 'scripts/start-dev.ps1'
$pnpm = (Get-Content (Join-Path $root 'frontend/package.json') -Raw | ConvertFrom-Json).packageManager
$commands = [System.Collections.Generic.List[string]]::new()
$windows = [System.Collections.Generic.List[string]]::new()
$uvResult = 0

function uv {
    $commands.Add(($args -join ' ').Replace('/', '\'))
    $script:LASTEXITCODE = $uvResult
}

function Start-Process {
    param($FilePath, $ArgumentList, $WindowStyle, $WorkingDirectory)
    $windows.Add("$WorkingDirectory $($ArgumentList -join ' ')".Replace('/', '\'))
}

function Assert-Command {
    param($Calls, [string[]]$Parts)
    foreach ($call in $Calls) {
        if (-not ($Parts | Where-Object { -not $call.Contains($_) })) { return }
    }
    throw "Missing command containing [$($Parts -join ', ')] in [$($Calls -join '; ')]"
}

& $setup 6>$null
if ($windows.Count) { throw 'Setup opened a service window.' }
Assert-Command $commands @("sync --project $root ", '--locked', '--extra frontend', '--extra dev')
foreach ($service in @($embedding, $llm)) {
    Assert-Command $commands @("sync --project $service ", '--locked', '--extra server')
}
Assert-Command $commands @('run', '--no-sync', $pnpm, 'install', '--frozen-lockfile')
Assert-Command $commands @('run', '--no-sync', 'download_models.py')

$commands.Clear()
$uvResult = 42
try {
    & $setup 6>$null
    throw 'Setup ignored a failed sync.'
} catch {
    if ($_.Exception.Message -notmatch '42' -or $commands.Count -ne 1) { throw }
}

$commands.Clear()
$uvResult = 0
& $launcher 6>$null
if ($commands.Count -or ($windows -match ' install ')) { throw 'Launcher repeated setup.' }
if ($windows.Count -ne 4) { throw 'Expected four development windows.' }
$server = 'uv run --locked --extra server'
Assert-Command $windows @($embedding, $server, 'embeddinggemma_service.main:app', '127.0.0.1', '--port 8100')
Assert-Command $windows @($llm, $server, 'litert_llm_service.main:app', '127.0.0.1', '--port 8101')
Assert-Command $windows @('oneshot.main:app', '127.0.0.1', '--port 8000')
Assert-Command $windows @($pnpm, 'frontend', 'dev')

# Swap existing paths so no external service checkout is required.
$windows.Clear()
& $launcher -EmbeddingPath $llm -LlmPath $embedding 6>$null
Assert-Command $windows @($llm, 'embeddinggemma_service.main:app')
Assert-Command $windows @($embedding, 'litert_llm_service.main:app')
Write-Host 'Development script checks passed.'
