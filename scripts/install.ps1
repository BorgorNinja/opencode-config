# Install this repo's OpenCode config into %USERPROFILE%\.config\opencode (Windows).
# Usage (PowerShell):
#   git clone https://github.com/BorgorNinja/opencode-config.git $HOME\opencode-config
#   .\opencode-config\scripts\install.ps1 [-WithAgyFast]
# Never touches your login (%LOCALAPPDATA%\opencode\auth.json equivalent) - run `opencode auth login` yourself.
param([switch]$WithAgyFast)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Src  = Join-Path $Repo "opencode"
$Dest = Join-Path $HOME ".config\opencode"
function Find-Cmd($names) { foreach ($n in $names) { $c = Get-Command $n -ErrorAction SilentlyContinue; if ($c) { return $c.Source } } return $null }
$Node   = Find-Cmd @("node")
$Python = Find-Cmd @("python3", "python", "py")
if (-not $Node)   { throw "node not found on PATH (need >=20 for agy-fast). Install Node first." }
if (-not $Python) { throw "python3 not found on PATH (memory MCP is stdlib-only). Install Python 3 first." }

$AgyMcp = Join-Path $HOME "agy-fast\dist\mcp-server.mjs"
$AgyEnabled = "true"
if (-not (Test-Path $AgyMcp)) {
  if ($WithAgyFast) {
    Write-Host "Cloning + building agy-fast (INK-Q/agy-fast) into ~/agy-fast ..."
    git clone --depth 1 https://github.com/INK-Q/agy-fast.git (Join-Path $HOME "agy-fast")
    Push-Location (Join-Path $HOME "agy-fast"); npm install --ignore-scripts; if ($LASTEXITCODE) { throw "agy-fast npm install failed" }; npm run build; Pop-Location
  } else {
    $AgyEnabled = "false"
    Write-Warning "~/agy-fast/dist/mcp-server.mjs not found - agy-fast MCP rendered disabled. Re-run with -WithAgyFast to clone+build it."
  }
}

if (Test-Path (Join-Path $Dest "opencode.jsonc")) {
  $Backup = "$Dest.backup-$(Get-Date -Format yyyyMMdd-HHmmss)"
  Write-Host "Backing up existing $Dest -> $Backup"; Copy-Item $Dest $Backup -Recurse
}
foreach ($d in @("plugin","memory","command","sleepytoken","agent")) { New-Item -ItemType Directory -Force (Join-Path $Dest $d) | Out-Null }
Copy-Item (Join-Path $Src "AGENTS.md") (Join-Path $Dest "AGENTS.md") -Force
Copy-Item (Join-Path $Src "package.json") (Join-Path $Dest "package.json") -Force
Copy-Item (Join-Path $Src "plugin\*.ts") (Join-Path $Dest "plugin\") -Force
Copy-Item (Join-Path $Src "memory\*.py") (Join-Path $Dest "memory\") -Force
Copy-Item (Join-Path $Src "command\*.md") (Join-Path $Dest "command\") -Force
Copy-Item (Join-Path $Src "sleepytoken\*.mjs") (Join-Path $Dest "sleepytoken\") -Force

# Render opencode.jsonc with THIS machine's paths (JSON-escape backslashes).
function JsonEscape($s) { return $s.Replace("\", "\\") }
$tpl = Get-Content (Join-Path $Src "opencode.jsonc.template") -Raw
$rendered = $tpl.Replace("@@AGY_FAST_MCP@@", (JsonEscape $AgyMcp)).Replace("@@NODE@@", (JsonEscape $Node)) `
                .Replace("@@PYTHON@@", (JsonEscape $Python)).Replace("@@HOME@@", (JsonEscape $HOME)) `
                .Replace("@@AGY_ENABLED@@", $AgyEnabled)
Set-Content (Join-Path $Dest "opencode.jsonc") $rendered -Encoding utf8
Write-Host "rendered opencode.jsonc (agy-fast enabled=$AgyEnabled)"

Push-Location $Dest
if (Get-Command bun -ErrorAction SilentlyContinue) { bun install } else { npm install --ignore-scripts }
Pop-Location
& $Node (Join-Path $Dest "sleepytoken\night.mjs") init
New-Item -ItemType Directory -Force (Join-Path $HOME "sleepytoken") | Out-Null

Write-Host "`nDone. Next: 1) opencode auth login  2) QUIT and restart opencode (config loads at startup)  3) smoke test /sleepytoken-status"
