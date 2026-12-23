# Build the website for /nocturne, export the favourite paintings, and deploy everything to Cloudflare.
# Run from anywhere:  powershell -File deploy\cloudflare\deploy.ps1   (add -SkipDeploy to only build, -Max 24 to limit examples)
param([switch]$SkipDeploy, [int]$Max = 0)
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$site = Join-Path $PSScriptRoot "site"

function Stop-IfFailed($step) { if ($LASTEXITCODE -ne 0) { Write-Host "Failed: $step (exit code $LASTEXITCODE)" -ForegroundColor Red; exit 1 } }

Write-Host "1/3 Building the website for /nocturne..."
Push-Location (Join-Path $root "frontend")
$env:VITE_BASE = "/nocturne/"; $env:VITE_API_BASE = "/nocturne"; $env:VITE_SITE_URL = "https://www.mehdihrairi.com"
npx vite build --outDir $site --emptyOutDir
$code = $LASTEXITCODE
Remove-Item Env:VITE_BASE, Env:VITE_API_BASE, Env:VITE_SITE_URL
Pop-Location
$LASTEXITCODE = $code; Stop-IfFailed "website build"

Write-Host "2/3 Exporting favourite paintings..."
Push-Location $root
$extra = @(); if ($Max -gt 0) { $extra = @("--max", "$Max") }
# The export is kept in deploy\cloudflare\showcase and committed, so GitHub can deploy the site without this PC.
& "$root\.venv\Scripts\python.exe" -m painter_pipeline.showcase --out "$PSScriptRoot\showcase" @extra
$code = $LASTEXITCODE
Pop-Location
$LASTEXITCODE = $code; Stop-IfFailed "painting export"
Copy-Item -Recurse -Force "$PSScriptRoot\showcase" "$site\showcase"

if (-not $SkipDeploy) {
  Write-Host "3/3 Deploying to Cloudflare..."
  Push-Location $PSScriptRoot
  npx wrangler deploy
  $code = $LASTEXITCODE
  Pop-Location
  $LASTEXITCODE = $code; Stop-IfFailed "wrangler deploy"
}
Write-Host "Done." -ForegroundColor Green
