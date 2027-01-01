# Copies the public files of this tool into a clone of the public repository and pushes them.
# Only listed files are copied, so private videos and notes cannot slip in.
# With -Release it also publishes RallySplitter-Setup.exe as the version of version.py, with its notes from
# CHANGELOG.md. Installed apps then offer the update. Older releases stay as the version history.
param([Parameter(Mandatory)][string]$Message, [switch]$Release)
# git writes progress to stderr, which must not count as an error in PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$source = Split-Path $PSScriptRoot
$repo = 'WolfgangZeno/rally-splitter'
$version = [regex]::Match((Get-Content "$source/version.py" -Raw), '"([\d.]+)"').Groups[1].Value
if ($Release) {
    $log = [IO.File]::ReadAllText("$source/CHANGELOG.md").Replace("`r", '')
    $notes = [regex]::Match($log, "(?s)## $([regex]::Escape($version)) [^\n]*\n(.*?)(?=\n## |\z)").Groups[1].Value.Trim()
    if (!$notes) { throw "CHANGELOG.md has no entry for $version" }
    if ((gh release list -R $repo --json tagName --jq '.[].tagName') -contains "v$version") { throw "v$version is already published" }
    $setup = Get-Item "$source/RallySplitter-Setup.exe"
    if ($setup.VersionInfo.ProductVersion.Trim() -ne $version) { throw 'Run build.ps1 first' }
    $newer = Get-ChildItem "$source/*.py", "$source/../00_shared files/win11_style.py", "$source/packaging/installer.iss" |
        Where-Object { $_.Name -notlike 'test_*' -and $_.LastWriteTime -gt $setup.LastWriteTime }
    if ($newer) { throw "Changed after the build: $($newer.Name -join ', ')" }
}
$clone = Join-Path $source 'build/public'
if (!(Test-Path "$clone/.git")) { git clone --quiet https://github.com/WolfgangZeno/rally-splitter.git $clone }
if ($LASTEXITCODE) { throw 'Clone failed' }
if (git -C $clone ls-remote --heads origin main) {
    git -C $clone pull --quiet --ff-only origin main
    if ($LASTEXITCODE) { throw 'Pull failed' }
}
$files = 'README.md', 'LICENSE', '.gitignore', 'app.py', 'court.py', 'detector.py', 'pipeline.py', 'review.py',
         'player.py', 'mpv_player.py', 'rallies.py', 'settings.py', 'language.py', 'flags.py', 'feedback.py', 'updates.py', 'version.py', 'CHANGELOG.md',
         'test_splitter.py', 'test_web.py', 'build.ps1', '.github/FUNDING.yml'
New-Item -ItemType Directory -Force "$clone/.github" | Out-Null
foreach ($file in $files) { Copy-Item -LiteralPath "$source/$file" -Destination "$clone/$file" -Force }
Copy-Item -LiteralPath "$source/../00_shared files/win11_style.py" -Destination "$clone/win11_style.py" -Force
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
if ($Release) {
    $file = Join-Path $source 'build/notes.md'
    [IO.File]::WriteAllText($file, $notes)
    gh release create "v$version" $setup.FullName -R $repo --target main --title "Rally Splitter $version" --notes-file $file
    if ($LASTEXITCODE) { throw 'Release failed' }
}
