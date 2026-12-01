<#
  Packages a distributable release: launcher + patcher + translations + the bundled
  DOSBox-X build.  The release contains NO game data - players point the launcher at
  their own HD/floppy images.

  .\release.ps1 -Version 0.1 [ -FrameworkDependent ]
#>
param(
    [string]$Version = '0.1',
    [switch]$FrameworkDependent
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$stage = Join-Path $root "build\release-$Version"
$zip = Join-Path $root "build\giten-mokushiroku-v$Version.zip"

Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $stage, "$stage\tools", "$stage\translation", "$stage\emulator", "$stage\game" | Out-Null

# launcher: one self-contained exe (no .NET install needed). WPF cannot be trimmed, so the
# runtime is compressed into the exe instead.  -FrameworkDependent gives the small build
# that needs the .NET 8 Desktop Runtime.
$pub = Join-Path $root 'build\launcher'
Remove-Item $pub -Recurse -Force -ErrorAction SilentlyContinue
if ($FrameworkDependent) {
    & dotnet publish (Join-Path $root 'Launcher\Launcher.csproj') -c Release -r win-x64 --self-contained false `
        -p:PublishSingleFile=true -p:DebugType=none -o $pub
} else {
    & dotnet publish (Join-Path $root 'Launcher\Launcher.csproj') -c Release -r win-x64 --self-contained true `
        -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true `
        -p:EnableCompressionInSingleFile=true -p:DebugType=none -o $pub
}
if ($LASTEXITCODE) { throw 'launcher publish failed' }
Copy-Item "$pub\GitenLauncher.exe" $stage -Force

# bundled Python (official embeddable build, stdlib only - the patcher needs nothing else)
$pyVer = '3.12.10'
$pySha = '4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3'
$pyZip = Join-Path $root "build\cache\python-$pyVer-embed-amd64.zip"
if (-not (Test-Path $pyZip)) {
    New-Item -ItemType Directory -Force (Split-Path $pyZip) | Out-Null
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$pyVer/python-$pyVer-embed-amd64.zip" -OutFile $pyZip -UseBasicParsing
}
if ((Get-FileHash $pyZip -Algorithm SHA256).Hash -ne $pySha) { throw "python embed zip checksum mismatch: $pyZip" }
Expand-Archive $pyZip "$stage\python" -Force

# patcher + language data
Copy-Item "$root\tools\*.py" "$stage\tools\"
Get-ChildItem "$root\translation" -Directory | ForEach-Object {
    Copy-Item $_.FullName "$stage\translation\" -Recurse
}

# bundled DOSBox-X build (GPLv2: its source and licence must ship with it)
$emu = Join-Path $root 'emulator'
if (Test-Path $emu) {
    Copy-Item "$emu\*" "$stage\emulator\" -Recurse -Exclude '*.hdi', '*.fdi', '*.iso', '*.dds', 'dbx.log'
    Copy-Item (Join-Path $root 'release\dosbox-x.conf') "$stage\emulator\dosbox-x.conf" -Force
} else {
    Write-Warning "no emulator\ folder - the release will not include DOSBox-X"
}
Copy-Item (Join-Path $root 'release\README.txt') $stage -Force
Copy-Item (Join-Path $root 'art') "$stage\art" -Recurse -Force

# empty game\ folder: a note file keeps it inside the zip (Compress-Archive drops empty folders)
Set-Content "$stage\game\README.txt" "Put your own PC-98 images here (optional - the launcher can also browse for them):`r`n`r`n  Giten Megami Tensei HD.hdi`r`n  Giten Megami Tensei Boot FD.fdi`r`n`r`nThe launcher finds them automatically under these exact names. Your originals are never modified."
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path "$stage\*" -DestinationPath $zip
Write-Host "release: $zip"
