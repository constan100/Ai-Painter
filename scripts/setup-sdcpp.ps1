#requires -Version 5.1
<#
Downloads the pinned stable-diffusion.cpp CUDA runtime used by the quality
image-generation backend. It does not download model weights: put your SDXL
Base GGUF anywhere and set PAINTER_IMAGEGEN_MODEL to that file.
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$destination = Join-Path $root '.tools\stable-diffusion.cpp'
$downloads = Join-Path $root '.cache\downloads'
$release = 'master-1278-f5917dd'

$assets = @(
    @{
        Name = 'cudart-sd-bin-win-cu12-x64.zip'
        Sha256 = 'fe20366827d357c00797eebb58244dddab7fd9a348d70090c3871004c320f38d'
    },
    @{
        Name = 'sd-master-f5917dd-bin-win-cuda12-x64.zip'
        Sha256 = 'dc814cb8bdb7e07225e1d354fdcf4dc281617fe4c1f56cad241c31aa18afd420'
    }
)

New-Item -ItemType Directory -Force -Path $destination, $downloads | Out-Null

foreach ($asset in $assets) {
    $archive = Join-Path $downloads $asset.Name
    $url = "https://github.com/leejet/stable-diffusion.cpp/releases/download/$release/$($asset.Name)"
    $needsDownload = $true
    if (Test-Path -LiteralPath $archive) {
        $actualHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -eq $asset.Sha256) {
            $needsDownload = $false
        }
    }
    if ($needsDownload) {
        Write-Host "Downloading $($asset.Name)..."
        & curl.exe -L --fail --retry 3 --retry-delay 2 -o $archive $url
        if ($LASTEXITCODE -ne 0) {
            throw "Download failed: $url"
        }
        $actualHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $asset.Sha256) {
            throw "SHA-256 mismatch for $($asset.Name): got $actualHash"
        }
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $destination -Force
}

$exe = Join-Path $destination 'sd-cli.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    throw "stable-diffusion.cpp extraction did not produce $exe"
}
Write-Host "stable-diffusion.cpp ready: $exe"
Write-Host "Next: set PAINTER_IMAGEGEN_MODEL to your downloaded SDXL Base .gguf and PAINTER_IMAGEGEN_BACKEND=sd_cpp."
Write-Host 'Check with: uv run painter-loop --show-config'
