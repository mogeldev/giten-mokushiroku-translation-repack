<#
  Builds the bundled DOSBox-X (the fork in dosbox-x/, branch ai-mcp-bridge) and stages the
  runtime files the launcher expects under emulator\.

  Needs Visual Studio 2022 Build Tools (C++ x64 toolset) - or set $MSBuild yourself.
  GPLv2: whatever you redistribute, ship this source and the licence with it.

  .\build-emulator.ps1
#>
param(
    [string]$MSBuild = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe',
    [string]$Config = 'Release',
    [string]$Platform = 'x64'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$src = Join-Path $root 'dosbox-x'
$out = Join-Path $root 'emulator'
if (-not (Test-Path (Join-Path $src 'vs\dosbox-x.sln'))) {
    throw "dosbox-x submodule missing - run: git submodule update --init --depth 1"
}
if (-not (Test-Path $MSBuild)) { throw "MSBuild not found: $MSBuild" }

& $MSBuild (Join-Path $src 'vs\dosbox-x.sln') /m:4 /t:Build "/p:Configuration=$Config" "/p:Platform=$Platform" /v:minimal
if ($LASTEXITCODE) { throw "DOSBox-X build failed ($LASTEXITCODE)" }

New-Item -ItemType Directory -Force $out | Out-Null
$exe = Join-Path $src "vs\bin\$Platform\$Config\dosbox-x.exe"
if (-not (Test-Path $exe)) { $exe = Get-ChildItem (Join-Path $src 'vs') -Recurse -Filter dosbox-x.exe | Select-Object -First 1 -ExpandProperty FullName }
if (-not (Test-Path $exe)) { throw 'dosbox-x.exe not found after the build' }
Copy-Item $exe $out -Force
foreach ($d in 'glshaders', 'languages', 'shaders', 'scripts') {
    $p = Join-Path $src $d
    if (Test-Path $p) { Copy-Item $p (Join-Path $out $d) -Recurse -Force }
}
foreach ($f in 'CHANGELOG.txt', 'README.txt') {
    $p = Join-Path $src $f
    if (Test-Path $p) { Copy-Item $p $out -Force }
}
Copy-Item (Join-Path $root 'release\dosbox-x.conf') (Join-Path $out 'dosbox-x.conf') -Force
Copy-Item (Join-Path $src 'COPYING') (Join-Path $out 'COPYING') -Force
Write-Host "emulator staged in $out"
