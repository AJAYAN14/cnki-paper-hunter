<#
.SYNOPSIS
  Launch a dedicated desktop Google Chrome instance with CDP remote debugging
  for background CNKI PDF downloading without interfering with your main Chrome.
#>
param(
    [int]$Port = 9223,
    [string]$UserDataDir = "D:\ChromeCNKI",
    [string]$DownloadDir = "",
    [string]$ChromePath = "C:\Program Files\Google\Chrome\Application\chrome.exe",
    [string]$StartUrl = "https://kns.cnki.net/kns8s/defaultresult/index"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $ChromePath)) {
    $alt = "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    if (Test-Path $alt) {
        $ChromePath = $alt
    } else {
        throw "Chrome executable not found at $ChromePath. Pass -ChromePath explicitly."
    }
}

# Check if CDP port is already responding
$env:NO_PROXY = "127.0.0.1,localhost"
try {
    $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/version" -TimeoutSec 2 -ErrorAction Stop
    if ($resp -and $resp.Browser) {
        Write-Host "==> Chrome CDP already running on 127.0.0.1:$Port ($($resp.Browser))" -ForegroundColor Green
        exit 0
    }
} catch {
    # Not running yet, proceed to launch
}

# Pre-write Default\Preferences so downloads save directly without prompts or built-in PDF viewer
if (-not (Test-Path $UserDataDir)) {
    New-Item -ItemType Directory -Force -Path $UserDataDir | Out-Null
}
if ($DownloadDir) {
    if (-not (Test-Path $DownloadDir)) {
        New-Item -ItemType Directory -Force -Path $DownloadDir | Out-Null
    }
    $defaultDir = Join-Path $UserDataDir "Default"
    if (-not (Test-Path $defaultDir)) {
        New-Item -ItemType Directory -Force -Path $defaultDir | Out-Null
    }
}

$pyCandidates = & where.exe python 2>$null
$pyPath = $null
foreach ($c in $pyCandidates) {
    $t = $c.Trim()
    if ($t -and ($t -notmatch "Microsoft\\WindowsApps\\python\.exe$")) {
        $pyPath = $t
        break
    }
}
if ($DownloadDir -and $pyPath) {
    $prefsPath = Join-Path (Join-Path $UserDataDir "Default") "Preferences"
    $mergePrefs = @'
import json, os, sys
prefs_path, dl_dir = sys.argv[1], sys.argv[2]
data = {}
if os.path.exists(prefs_path) and os.path.getsize(prefs_path) > 0:
    try:
        with open(prefs_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
data.setdefault("download", {}).update({
    "default_directory": dl_dir,
    "prompt_for_download": False,
    "directory_upgrade": True,
})
data.setdefault("plugins", {})["always_open_pdf_externally"] = True
os.makedirs(os.path.dirname(prefs_path), exist_ok=True)
with open(prefs_path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
'@
    $mergePrefs | & $pyPath - $prefsPath $DownloadDir
}

# Launch via Win32_Process.Create so the Chrome process survives when this shell exits
$cmd = "`"$ChromePath`" --remote-debugging-port=$Port --remote-debugging-address=127.0.0.1 --user-data-dir=`"$UserDataDir`" --no-first-run --no-default-browser-check `"$StartUrl`""
Write-Host "==> Starting Chrome CDP on 127.0.0.1:$Port (profile: $UserDataDir)..." -ForegroundColor Cyan
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd }
if ($res.ReturnValue -ne 0) {
    throw "Win32_Process.Create failed with ReturnValue=$($res.ReturnValue)"
}

# Wait up to 15s for CDP endpoint to come up
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/version" -TimeoutSec 2 -ErrorAction Stop
        if ($resp -and $resp.Browser) {
            Write-Host "==> Chrome CDP ready: http://127.0.0.1:$Port ($($resp.Browser))" -ForegroundColor Green
            $ready = $true
            break
        }
    } catch { }
}
if (-not $ready) {
    throw "Chrome launched (PID=$($res.ProcessId)) but CDP port $Port did not respond within 15s."
}
