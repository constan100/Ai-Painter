[CmdletBinding()]
param(
    [switch]$SkipDockerBuild,
    [switch]$SkipNpm,
    [switch]$SkipSync,
    [switch]$SkipImageGen
)

$ErrorActionPreference = 'Stop'
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root

$Cache = Join-Path $Root '.cache'
$Tools = Join-Path $Root '.tools'
New-Item -ItemType Directory -Path $Cache, $Tools -Force | Out-Null
$env:UV_CACHE_DIR = Join-Path $Cache 'uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $Tools 'python'
$env:npm_config_cache = Join-Path $Cache 'npm'
$env:npm_config_update_notifier = 'false'

if (-not $SkipSync) {
    Write-Host '[1/5] Syncing the orchestrator Python environment (Python 3.12)...'
    & uv sync --extra dev --python 3.12
    if ($LASTEXITCODE -ne 0) { throw 'uv sync failed' }
    if ($env:OS -eq 'Windows_NT') {
        # The workspace can inherit a Low integrity label. A Python process at
        # Low integrity cannot open Docker Desktop's named pipe. Raising only
        # the venv to Medium lets the project Python launch docker.exe.
        foreach ($DirToRelabel in @((Join-Path $Root '.venv'), (Join-Path $Root '.tools\python'))) {
            if (Test-Path -LiteralPath $DirToRelabel) {
                & icacls $DirToRelabel /setintegritylevel M /T /C /Q | Out-Null
                if ($LASTEXITCODE -ne 0) { throw "could not set the integrity label on $DirToRelabel" }
            }
        }
    }
} else {
    Write-Host '[1/5] Skipping uv sync'
}

$McpCli = Join-Path $Root '.tools\mcp-searxng\node_modules\mcp-searxng\dist\cli.js'
if (-not $SkipNpm -and -not (Test-Path -LiteralPath $McpCli)) {
    Write-Host '[2/5] Installing mcp-searxng 2.14.0 locally...'
    $McpDir = Join-Path $Tools 'mcp-searxng'
    New-Item -ItemType Directory -Path $McpDir -Force | Out-Null
    Push-Location $McpDir
    try {
        & npm install --no-save --no-package-lock --no-audit --no-fund mcp-searxng@2.14.0
        if ($LASTEXITCODE -ne 0) { throw 'npm install mcp-searxng failed' }
    } finally {
        Pop-Location
    }
} else {
    Write-Host '[2/5] mcp-searxng already installed or skipped'
}

$Image = 'painter-hydrogen-brush:local'
if (-not $SkipDockerBuild) {
    Write-Host '[3/5] Building the local Hydrogen Brush Linux runtime image...'
    & docker build --file (Join-Path $Root 'docker\hydrogen\Dockerfile') --tag $Image (Join-Path $Root 'docker\hydrogen')
    if ($LASTEXITCODE -ne 0) { throw 'docker build failed' }
} else {
    Write-Host '[3/5] Skipping Docker image build'
}

Write-Host '[4/5] Compiling the unchanged upstream C bridge for Linux and smoke-testing imports...'
$Repo = Join-Path $Root 'hydrogen-brush-public'
& docker run --rm --volume "${Root}:/workspace" --workdir /workspace/hydrogen-brush-public $Image `
    bash -lc 'cc -shared -fPIC -O3 engine/_mypaint_bridge.c $(pkg-config --cflags libmypaint) -o engine/_mypaint_bridge.so $(pkg-config --libs libmypaint) -lm'
if ($LASTEXITCODE -ne 0) { throw 'bridge compilation failed' }
& docker run --rm --volume "${Root}:/workspace" --workdir /workspace/hydrogen-brush-public $Image `
    bash -lc 'g++ -shared -fPIC -O3 engine/_ink_brush.cpp -o engine/_ink_brush.so'
if ($LASTEXITCODE -ne 0) { throw 'ink brush compilation failed' }
& docker run --rm --volume "${Root}:/workspace" --workdir /workspace/hydrogen-brush-public $Image `
    python -c "from engine.mypaint_canvas import MyPaintCanvas; c=MyPaintCanvas(64,64); c.close(); print('Hydrogen Brush native bridge import OK')"
if ($LASTEXITCODE -ne 0) { throw 'Hydrogen Brush import smoke test failed' }

$Dirty = & git -C $Repo status --porcelain
if ($LASTEXITCODE -eq 0) {
    if ($Dirty) { Write-Warning 'Upstream working tree is not clean:' } else { Write-Host 'Upstream tracked files remain clean.' }
    if ($Dirty) { $Dirty | ForEach-Object { Write-Host "  $_" } }
}

if (-not $SkipImageGen) {
    Write-Host ''
    Write-Host '[5/5] Setting up the local image-generation runtime...'
    & (Join-Path $PSScriptRoot 'setup-imagegen.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'image-generation setup failed' }
}

Write-Host ''
Write-Host 'Setup complete. Give a subject to paint:'
Write-Host '  uv run painter-loop "a lighthouse on a rocky coast at sunset"'
Write-Host 'Or omit the subject to let the local model propose ideas:'
Write-Host '  uv run painter-loop'
