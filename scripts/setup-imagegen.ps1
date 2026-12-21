[CmdletBinding()]
param(
    [string]$Model = 'stabilityai/sdxl-turbo',
    [switch]$SkipDownload
)

$ErrorActionPreference = 'Stop'
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root
$Cache = Join-Path $Root '.cache'
$Venv = Join-Path $Root '.tools\imagegen-venv'
$Py = Join-Path $Venv 'Scripts\python.exe'
$env:UV_CACHE_DIR = Join-Path $Cache 'uv'
$env:HF_HOME = Join-Path $Cache 'huggingface'
$env:HF_HUB_CACHE = Join-Path $env:HF_HOME 'hub'

New-Item -ItemType Directory -Path $Cache, (Join-Path $Root '.tools') -Force | Out-Null

if (-not (Test-Path -LiteralPath $Py)) {
    Write-Host 'Creating isolated image-generation Python environment...'
    & uv venv --python 3.12 $Venv
    if ($LASTEXITCODE -ne 0) { throw 'could not create imagegen venv' }
}

Write-Host 'Installing CUDA PyTorch and diffusers (large first-time download)...'
& uv pip install --python $Py --index-url 'https://download.pytorch.org/whl/cu128' 'torch==2.10.0'
if ($LASTEXITCODE -ne 0) { throw 'torch install failed' }
& uv pip install --python $Py 'diffusers>=0.35' 'transformers>=4.50' 'accelerate>=1.0' 'safetensors>=0.5' 'pillow>=10.4' 'huggingface-hub>=0.30'
if ($LASTEXITCODE -ne 0) { throw 'diffusers dependency install failed' }

$ModelSafe = $Model -replace '[^A-Za-z0-9_.-]', '_'
$Marker = Join-Path $Cache "imagegen-model-$ModelSafe.txt"
if (-not $SkipDownload -and -not (Test-Path -LiteralPath $Marker)) {
    Write-Host "Downloading text-to-image model $Model (several GB)..."
    $Worker = Join-Path $Root 'scripts\imagegen_worker.py'
    & $Py $Worker --model $Model --cache-dir $env:HF_HOME --download-only
    if ($LASTEXITCODE -ne 0) { throw 'image-generation model download failed' }
    Set-Content -LiteralPath $Marker -Value $Model -Encoding UTF8
}

Write-Host 'Image-generation runtime is ready. On Windows the pipeline temporarily unloads the LM Studio LLM, uses GPU, and restores it.'
