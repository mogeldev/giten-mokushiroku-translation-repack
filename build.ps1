<#
  Builds a patched hard-disk image from your own copy of the game.
  Game data is never committed and never leaves your machine except into out\.

  .\build.ps1 -Hd "C:\path\Giten Megami Tensei HD.hdi" -Lang en
#>
param(
    [Parameter(Mandatory = $true)][string]$Hd,
    [string]$Lang = 'en',
    [string]$Out = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$hd = (Resolve-Path $Hd).Path
if (-not $Out) { $Out = Join-Path $root "out\Giten Megami Tensei HD ($Lang).hdi" }
$disc = Join-Path $root 'work\disc'

if (-not (Test-Path (Join-Path $disc 'MS0017.BIN'))) {
    Write-Host "unpacking $hd ..."
    & python -I -X utf8 (Join-Path $root 'tools\hdi.py') $hd unpack DDS98 $disc
    if ($LASTEXITCODE) { throw 'unpack failed' }
}

$scripts = Join-Path $root "translation\$Lang\scripts.json"
$tables = Join-Path $root "translation\$Lang\tables.json"
New-Item -ItemType Directory -Force (Split-Path -Parent $Out) | Out-Null
& python -I -X utf8 (Join-Path $root 'tools\patch_game.py') build $hd $disc $scripts $tables $Out
if ($LASTEXITCODE) { throw 'patch failed' }
Write-Host "patched image: $Out"
