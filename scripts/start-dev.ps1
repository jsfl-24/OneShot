param(
    [string]$EmbeddingPath,
    [string]$LlmPath
)

$ErrorActionPreference = 'Stop'
$repoPath = Split-Path -Parent $PSScriptRoot
if (-not $EmbeddingPath) { $EmbeddingPath = Join-Path $repoPath 'services/embedding-service' }
if (-not $LlmPath) { $LlmPath = Join-Path $repoPath 'services/llm-service' }
$services = @(
    @{ Name = 'EmbeddingGemma'; Path = $EmbeddingPath; Command = 'uv run --locked --extra server uvicorn embeddinggemma_service.main:app --host 127.0.0.1 --port 8100' },
    @{ Name = 'LiteRT LLM'; Path = $LlmPath; Command = 'uv run --locked --extra server uvicorn litert_llm_service.main:app --host 127.0.0.1 --port 8101' },
    @{ Name = 'OneShot API'; Path = $repoPath; Command = 'uv run --no-sync uvicorn oneshot.main:app --host 127.0.0.1 --port 8000' },
    @{ Name = 'OneShot Vue'; Path = $repoPath; Command = 'uv run --no-sync npx --yes pnpm@11.25.0 --dir frontend dev' }
)

foreach ($service in $services) {
    if (-not (Test-Path -LiteralPath $service.Path -PathType Container)) {
        throw "Missing $($service.Name) directory at $($service.Path)"
    }
}

foreach ($service in $services) {
    Start-Process powershell.exe -WindowStyle Normal -WorkingDirectory $service.Path -ArgumentList @(
        '-NoExit', '-Command', $service.Command
    )
    Write-Host "Started $($service.Name)"
}

Write-Host 'Vue UI: http://127.0.0.1:5173/'
Write-Host 'FastAPI docs: http://127.0.0.1:8000/docs'
