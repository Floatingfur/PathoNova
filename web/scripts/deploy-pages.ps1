# Publish only web/public/ to the gh-pages branch used by GitHub Pages.
# This script never commits or pushes main, and never includes tests, tooling,
# package-lock or anything outside the curated public directory.
param([switch]$Direct)
$ErrorActionPreference = 'Stop'

$script:gitOverride = @()
if ($Direct) {
    # -Direct bypasses a stale local Git proxy setting for this invocation only.
    $script:gitOverride = @('-c', 'http.proxy=', '-c', 'https.proxy=', '-c', 'http.https://github.com.proxy=')
}
function Invoke-RepoGit {
    # Native git writes progress (and expected fetch misses) to stderr; never let
    # Windows PowerShell turn that into a terminating error before $LASTEXITCODE is checked.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & git @script:gitOverride @args
    } finally {
        $ErrorActionPreference = $previous
    }
}

$web = Split-Path -Parent $PSScriptRoot
$repo = (& git @script:gitOverride -C $web rev-parse --show-toplevel | Select-Object -First 1).Trim()
$pub = (Resolve-Path (Join-Path $web 'public')).Path
$creditFile = Join-Path $pub 'demo\credits.json'
if (-not (Test-Path $creditFile)) { throw 'demo/credits.json is missing; refusing to publish.' }
if (-not (Test-Path (Join-Path $pub 'index.html'))) { throw 'public/index.html is missing.' }

$blockedExtensions = @('.onnx', '.npz', '.npy', '.pt', '.pth', '.safetensors', '.svs', '.csv', '.pdf', '.zip', '.7z', '.exe', '.dll', '.key', '.pem', '.pfx')
$allowedModelNames = @('lunit.int8.onnx', 'dinov2.int8.onnx')
$modelsDir = (Join-Path $pub 'models')
$publicFiles = @(Get-ChildItem -LiteralPath $pub -Recurse -File -Force)
foreach ($file in $publicFiles) {
    if ($blockedExtensions -contains $file.Extension.ToLowerInvariant()) {
        $isAllowedModel = ($file.Extension.ToLowerInvariant() -eq '.onnx') -and
            ($file.DirectoryName -eq $modelsDir) -and ($allowedModelNames -contains $file.Name)
        if (-not $isAllowedModel) {
            throw "Blocked file type in public directory: $($file.FullName)"
        }
    }
    if ($file.Name -like '.env*' -or $file.Name -like '*.local.*') {
        throw "Blocked private-style file in public directory: $($file.FullName)"
    }
    if ($file.FullName -match '[\\/]_work[\\/]|[\\/]node_modules[\\/]') {
        throw "Temporary/tooling path in public directory: $($file.FullName)"
    }
    if ($file.Length -gt 30MB) {
        throw "Unexpectedly large public file (>30 MB): $($file.FullName)"
    }
}

$remote = (& git @script:gitOverride -C $repo remote get-url origin | Select-Object -First 1).Trim()
if (-not $remote) { throw 'The repository has no origin remote.' }
$tempRoot = [System.IO.Path]::GetTempPath()
$temp = Join-Path $tempRoot ('pathonova-pages-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null

try {
    Invoke-RepoGit -C $temp init -b gh-pages | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'git init failed' }
    Invoke-RepoGit -C $temp remote add origin $remote

    $hasRemoteBranch = $false
    Invoke-RepoGit -C $temp fetch --depth=1 origin gh-pages 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Invoke-RepoGit -C $temp checkout -B gh-pages FETCH_HEAD | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Could not check out the existing gh-pages branch.' }
        $hasRemoteBranch = $true
        Get-ChildItem -LiteralPath $temp -Force | Where-Object { $_.Name -ne '.git' } | Remove-Item -Recurse -Force
    }

    Get-ChildItem -LiteralPath $pub -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $temp -Recurse -Force
    }
    $nojekyll = Join-Path $temp '.nojekyll'
    if (-not (Test-Path $nojekyll)) { New-Item -ItemType File -Path $nojekyll | Out-Null }
    Invoke-RepoGit -C $temp add -A
    if ($LASTEXITCODE -ne 0) { throw 'git add failed' }
    $changes = Invoke-RepoGit -C $temp status --porcelain
    if ($hasRemoteBranch -and -not $changes) {
        Write-Host 'gh-pages is already up to date.'
        return
    }
    $name = (& git @script:gitOverride -C $repo config user.name)
    if (-not $name) { $name = 'PathoNova' }
    $email = (& git @script:gitOverride -C $repo config user.email)
    if (-not $email) { $email = 'PathoNova@users.noreply.github.com' }
    Invoke-RepoGit -C $temp -c "user.name=$name" -c "user.email=$email" commit -m 'Deploy PathoNova 2.2 web demo' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'git commit failed' }
    Invoke-RepoGit -C $temp push origin HEAD:refs/heads/gh-pages
    if ($LASTEXITCODE -ne 0) { throw 'git push failed' }
    Write-Host 'Published public/ to gh-pages.'
} finally {
    # The directory name was generated above under the OS temp directory.
    if ((Test-Path -LiteralPath $temp) -and $temp.StartsWith($tempRoot) -and (Split-Path -Leaf $temp) -like 'pathonova-pages-*') {
        Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
