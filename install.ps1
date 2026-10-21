# Installe les commandes et skills de ce dépôt sous Windows (PowerShell 5.1 ou 7).
#
#   powershell -ExecutionPolicy Bypass -File .\install.ps1            copie ; n'écrase rien
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Force     écrase
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -AvecScripts
#       pose aussi bin\ et hooks\ (scripts bash : demandent Git for Windows, voir README)
#
# Cible : %USERPROFILE%\.claude (ou $env:CLAUDE_HOME). Redémarre Claude Code après.

param(
  [switch]$Force,
  [switch]$AvecScripts
)

$ErrorActionPreference = 'Stop'
$Source = $PSScriptRoot
$Cible = if ($env:CLAUDE_HOME) { $env:CLAUDE_HOME } else { Join-Path $env:USERPROFILE '.claude' }

function Poser([string]$Src, [string]$Dst) {
  $nom = Split-Path $Dst -Leaf
  if (Test-Path -LiteralPath $Dst) {
    if (-not $Force) {
      Write-Host "  · $nom — existe déjà, ignoré (-Force pour écraser)"
      return
    }
    Remove-Item -LiteralPath $Dst -Recurse -Force
  }
  Copy-Item -LiteralPath $Src -Destination $Dst -Recurse
  Write-Host "  ✓ $nom"
}

foreach ($d in 'commands', 'skills') {
  New-Item -ItemType Directory -Force -Path (Join-Path $Cible $d) | Out-Null
}

Write-Host "Commandes → $Cible\commands\"
Get-ChildItem -LiteralPath (Join-Path $Source 'commands') -Filter *.md | ForEach-Object {
  Poser $_.FullName (Join-Path $Cible "commands\$($_.Name)")
}

Write-Host "Skills → $Cible\skills\"
Get-ChildItem -LiteralPath (Join-Path $Source 'skills') -Directory | ForEach-Object {
  Poser $_.FullName (Join-Path $Cible "skills\$($_.Name)")
}

if ($AvecScripts) {
  $Bin = if ($env:CLAUDE_BIN) { $env:CLAUDE_BIN } else { Join-Path $env:USERPROFILE 'bin' }
  New-Item -ItemType Directory -Force -Path $Bin, (Join-Path $Cible 'hooks') | Out-Null
  Write-Host "Scripts → $Bin\"
  Get-ChildItem -LiteralPath (Join-Path $Source 'bin') -File | ForEach-Object {
    Poser $_.FullName (Join-Path $Bin $_.Name)
  }
  Write-Host "Hooks → $Cible\hooks\"
  Get-ChildItem -LiteralPath (Join-Path $Source 'hooks') -Filter *.sh | ForEach-Object {
    Poser $_.FullName (Join-Path $Cible "hooks\$($_.Name)")
  }
  # Un script bash aux fins de ligne Windows (CRLF) échoue : « $'\r': command not found ».
  $crlf = Get-ChildItem -LiteralPath $Bin, (Join-Path $Cible 'hooks') -File |
    Where-Object { [IO.File]::ReadAllText($_.FullName).Contains("`r`n") }
  if ($crlf) {
    Write-Warning "Fins de ligne CRLF dans : $($crlf.Name -join ', '). Reclone avec : git -c core.autocrlf=false clone <url>"
  }
}

Write-Host ""
Write-Host "Terminé. Redémarre Claude Code, puis tape / pour voir les commandes."
if (-not $AvecScripts) {
  Write-Host "Les scripts (cl, agy-delegate, budget-tokens) et les hooks n'ont pas été posés : voir README, section Windows."
}
