# Builds RallySplitter.exe (portable, private use) and RallySplitter-Setup.exe (installer for other PCs).
# Only the portable file contains FFmpeg (GPL). Setup downloads it and mpv, so do not publish the portable file.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -c 'import sv_ttk, tkinterdnd2'
if ($LASTEXITCODE) { throw 'Run: python -m pip install sv-ttk==2.6.1 tkinterdnd2==0.7.0' }
if (!(Test-Path '.vendor/imageio_ffmpeg/binaries/ffmpeg*.exe')) {
    python -m pip install --target .vendor imageio-ffmpeg==0.6.0
    if ($LASTEXITCODE) { throw 'FFmpeg install failed' }
}
$ff = (Get-ChildItem .vendor/imageio_ffmpeg/binaries/ffmpeg*.exe)[0].FullName
$icon = Join-Path $PSScriptRoot 'packaging/RallySplitter.ico'
$common = @('--noconfirm', '--windowed', '--noupx', '--name', 'RallySplitter', '--icon', $icon, '--specpath', 'build',
            '--paths', (Join-Path $PSScriptRoot '../00_shared files'), '--collect-data', 'sv_ttk')

# The installed version is a folder, so it starts without unpacking itself each time.
python -m PyInstaller @common --onedir --workpath build/folder app.py
if ($LASTEXITCODE) { throw 'Build failed' }
python -m PyInstaller @common --add-binary "$ff;." --onefile --workpath build/single --distpath dist/portable app.py
if ($LASTEXITCODE) { throw 'Portable build failed' }
Copy-Item -LiteralPath dist/portable/RallySplitter.exe -Destination RallySplitter.exe -Force

$iscc = @('.vendor/innosetup/ISCC.exe', "${env:ProgramFiles(x86)}/Inno Setup 6/ISCC.exe",
          "$env:LOCALAPPDATA/Programs/Inno Setup 6/ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (!$iscc) { throw 'Inno Setup 6 is missing. Run: winget install JRSoftware.InnoSetup' }
$version = [regex]::Match((Get-Content version.py -Raw), '"([\d.]+)"').Groups[1].Value
& $iscc /Qp "/DVersion=$version" packaging/installer.iss
if ($LASTEXITCODE) { throw 'Installer failed' }
Get-Item RallySplitter.exe, RallySplitter-Setup.exe | Select-Object Name, Length
