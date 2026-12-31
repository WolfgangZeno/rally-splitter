# Copies the public files of this tool into a clone of the public repository and pushes them.
# Only listed files are copied, so private videos and notes cannot slip in.
param([Parameter(Mandatory)][string]$Message)
# git writes progress to stderr, which must not count as an error in PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$source = Split-Path $PSScriptRoot
$clone = Join-Path $source 'build/public'
if (!(Test-Path "$clone/.git")) { git clone --quiet https://github.com/WolfgangZeno/rally-splitter.git $clone }
if ($LASTEXITCODE) { throw 'Clone failed' }
if (git -C $clone ls-remote --heads origin main) {
    git -C $clone pull --quiet --ff-only origin main
    if ($LASTEXITCODE) { throw 'Pull failed' }
}
$files = 'README.md', 'LICENSE', '.gitignore', 'app.py', 'court.py', 'detector.py', 'pipeline.py', 'review.py',
         'test_splitter.py', 'test_web.py', 'build.ps1'
foreach ($file in $files) { Copy-Item -LiteralPath "$source/$file" -Destination "$clone/$file" -Force }
foreach ($folder in 'web', 'packaging') {
    if (Test-Path "$clone/$folder") { Remove-Item -Recurse -Force "$clone/$folder" }
    Copy-Item -Recurse -LiteralPath "$source/$folder" -Destination "$clone/$folder"
}
git -C $clone add -A
git -C $clone status --short
git -C $clone -c user.name=WolfgangZeno -c user.email=142213221+WolfgangZeno@users.noreply.github.com commit --quiet -m $Message -m 'Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>'
if ($LASTEXITCODE) { throw 'Nothing to publish or commit failed' }
git -C $clone push --quiet origin HEAD:main
if ($LASTEXITCODE) { throw 'Push failed' }
# The gh-pages branch holds only web/ and is what GitHub Pages serves to iPhones.
git -C $clone subtree split --quiet --prefix web -b gh-pages-new | Out-Null
if ($LASTEXITCODE) { throw 'Split failed' }
git -C $clone push --quiet --force origin gh-pages-new:gh-pages
$failed = $LASTEXITCODE
git -C $clone branch --quiet -D gh-pages-new
if ($failed) { throw 'Web push failed' }
