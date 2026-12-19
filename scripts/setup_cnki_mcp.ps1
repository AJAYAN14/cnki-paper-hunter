<#
.SYNOPSIS
  Install cnki-mcp-server + Playwright Chromium and safely merge the `cnki`
  entry into Google Antigravity's mcp_config.json without overwriting existing servers.
#>

$ErrorActionPreference = "Stop"

Write-Host "==> 1. Detecting real Python executable..." -ForegroundColor Cyan
$candidates = & where.exe python 2>$null
if (-not $candidates) {
    throw "No python executable found in PATH. Please install Python 3.10+ first."
}

$pythonPath = $null
foreach ($c in $candidates) {
    $trimmed = $c.Trim()
    if ($trimmed -and ($trimmed -notmatch "Microsoft\\WindowsApps\\python\.exe$")) {
        $pythonPath = $trimmed
        break
    }
}
if (-not $pythonPath) {
    throw "Only Microsoft Store python stub found. Please install Python 3.10+ from python.org."
}
Write-Host "    Found Python: $pythonPath"

Write-Host "==> 2. Installing cnki-mcp-server..." -ForegroundColor Cyan
& $pythonPath -m pip install --upgrade cnki-mcp-server
if ($LASTEXITCODE -ne 0) {
    throw "pip install cnki-mcp-server failed (exit code $LASTEXITCODE)."
}

Write-Host "==> 3. Installing Playwright Chromium..." -ForegroundColor Cyan
& $pythonPath -m playwright install chromium
if ($LASTEXITCODE -ne 0) {
    throw "playwright install chromium failed (exit code $LASTEXITCODE)."
}

Write-Host "==> 4. Merging `cnki` into Antigravity mcp_config.json..." -ForegroundColor Cyan
$configDir = Join-Path $env:USERPROFILE ".gemini\config"
$configPath = Join-Path $configDir "mcp_config.json"

if (-not (Test-Path $configDir)) {
    New-Item -ItemType Directory -Force -Path $configDir | Out-Null
}

# Use Python's json module to avoid PowerShell ConvertTo-Json depth/encoding quirks
# and never print existing server credentials to stdout.
$mergePy = @'
import json
import os
import sys

config_path = sys.argv[1]
python_path = sys.argv[2]

data = {}
if os.path.exists(config_path) and os.path.getsize(config_path) > 0:
    with open(config_path, "r", encoding="utf-8") as f:
        data = json.load(f)

if not isinstance(data, dict):
    raise SystemExit("Existing mcp_config.json root is not a JSON object.")

servers = data.setdefault("mcpServers", {})
if not isinstance(servers, dict):
    raise SystemExit("Existing mcpServers field is not a JSON object.")

servers["cnki"] = {
    "command": python_path,
    "args": ["-m", "cnki_mcp"],
    "env": {
        "NO_PROXY": "cnki.net,*.cnki.net"
    }
}

with open(config_path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write("\n")

print("Valid JSON. Configured mcpServers:", ", ".join(servers.keys()))
'@

$mergePy | & $pythonPath - $configPath $pythonPath
if ($LASTEXITCODE -ne 0) {
    throw "Failed to merge mcp_config.json (exit code $LASTEXITCODE)."
}

Write-Host "==> Done!" -ForegroundColor Green
Write-Host "    Config file: $configPath"
Write-Host "    Next: Refresh MCP Servers (or restart Antigravity) to load the 6 cnki tools."
