param(
    [string]$EmbeddingPath = 'E:\Projects\embeddinggemma-service',
    [string]$LlmPath = 'D:\LLM\liteRT\llm-service'
)

$repoPath = Split-Path -Parent $PSScriptRoot
$services = @(
    @{ Name = 'EmbeddingGemma'; Path = $EmbeddingPath; Command = 'uv run uvicorn embeddinggemma_service.main:app --host 127.0.0.1 --port 8100' },
    @{ Name = 'LiteRT LLM'; Path = $LlmPath; Command = 'uv run uvicorn litert_llm_service.main:app --host 127.0.0.1 --port 8101' },
    @{ Name = 'OneShot API'; Path = $repoPath; Command = 'uv run --no-sync uvicorn oneshot.main:app --host 127.0.0.1 --port 8000' },
    @{ Name = 'OneShot Vue'; Path = $repoPath; Command = 'uv run --no-sync npx --yes pnpm@11.25.0 --dir frontend install --frozen-lockfile; if ($LASTEXITCODE -eq 0) { uv run --no-sync npx --yes pnpm@11.25.0 --dir frontend dev }' }
)

foreach ($service in $services) {
    if (-not (Test-Path -LiteralPath $service.Path -PathType Container)) {
        throw "Missing $($service.Name) directory at $($service.Path)"
    }
}

uv sync --project $repoPath --locked --extra frontend --extra dev
if ($LASTEXITCODE -ne 0) {
    throw 'Could not sync the OneShot uv environment.'
}

foreach ($service in $services) {
    $command = "Set-Location -LiteralPath '$($service.Path.Replace("'", "''"))'; $($service.Command)"
    Start-Process powershell.exe -WindowStyle Normal -ArgumentList @(
        '-NoExit', '-Command', $command
    )
    Write-Host "Started $($service.Name)"
}

Write-Host 'Vue UI: http://127.0.0.1:5173/'
Write-Host 'Backup HTML UI: http://127.0.0.1:8000/ui/'
