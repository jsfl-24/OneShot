$ErrorActionPreference = 'Stop'
$repoPath = Split-Path -Parent $PSScriptRoot

function Invoke-SetupUv {
    param([string]$Task, [string[]]$UvArguments)

    Write-Host $Task
    uv @UvArguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Task failed (uv exit code $LASTEXITCODE)."
    }
}

Invoke-SetupUv 'Installing OneShot dependencies' @(
    'sync', '--project', $repoPath, '--locked', '--extra', 'frontend', '--extra', 'dev'
)

foreach ($service in @('embedding-service', 'llm-service')) {
    $servicePath = Join-Path $repoPath "services/$service"
    Invoke-SetupUv "Installing $service dependencies" @(
        'sync', '--project', $servicePath, '--locked', '--extra', 'server'
    )
}

Invoke-SetupUv 'Installing Vue dependencies' @(
    'run', '--project', $repoPath, '--no-sync', 'npx', '--yes', 'pnpm@11.25.0',
    '--dir', (Join-Path $repoPath 'frontend'), 'install', '--frozen-lockfile'
)

Invoke-SetupUv 'Verifying and downloading model files' @(
    'run', '--project', $repoPath, '--no-sync', 'python',
    (Join-Path $PSScriptRoot 'download_models.py')
)

Write-Host 'Setup complete. Run .\scripts\start-dev.ps1 from the OneShot root.'
