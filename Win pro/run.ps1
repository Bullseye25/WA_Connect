# Turnkey launcher for WA_Connect (Raza-AI) on Windows.
# Sets up Node.js, Python/Modal SDK, Modal account, .env, allowed_numbers.txt, Modal storage & deploy, then runs WhatsApp bridge.
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$env:PATH = "$PSScriptRoot\.venv\Scripts;$env:USERPROFILE\.local\node;$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts;$env:PATH"

function Pause-Exit([string]$Msg = "Press Enter to close...") {
  Write-Host ""
  Read-Host $Msg | Out-Null
  exit 1
}

function Set-EnvVar([string]$Key, [string]$Val) {
  $lines = if (Test-Path ".env") { Get-Content ".env" -Encoding UTF8 } else { @() }
  $out = @()
  $found = $false
  foreach ($line in $lines) {
    if ($line -like "$Key=*") {
      $out += "$Key=$Val"
      $found = $true
    } else {
      $out += $line
    }
  }
  if (-not $found) { $out += "$Key=$Val" }
  $out | Set-Content ".env" -Encoding UTF8
}

function Load-DotEnv {
  if (-not (Test-Path ".env")) { return }
  foreach ($line in Get-Content ".env" -Encoding UTF8) {
    if ($line -match '^\s*([^#=]+?)=(.*)$') {
      [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
    }
  }
}

Clear-Host
Write-Host @"
======================================================================
  WA_Connect - Raza-AI (WhatsApp Film-Booking CRM Assistant - Windows)
======================================================================
  How Raza-AI assists your customers:
   * Links to your WhatsApp and replies only to numbers in allowed_numbers.txt
   * Answers in polite, simple English using GroqCloud (hosted on Modal.com)
   * Remembers the last 15 messages + a rolling conversation summary
   * Understands English voice notes (Whisper) & images (Vision)
   * Sends film details & posters on request, picks adjacent seats, and
     creates support tickets (Tickets/) for unanswered cinema questions

  MVP NOTICE:
   This is an MVP demo showing how a WhatsApp CRM film-booking tool works.
   All showtimes, prices, and booked tickets (Booking/*.txt) are DUMMY /
   SIMULATED data - no real cinema tickets are purchased.
======================================================================
"@
Write-Host ""

# 1. Node.js auto-setup (no admin rights needed)
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Write-Host "Node.js not found. Installing Node.js LTS to $env:USERPROFILE\.local\node ..."
  try {
    $arch = if ([Environment]::Is64BitOperatingSystem) { if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "x64" } } else { "x86" }
    $idx = Invoke-RestMethod "https://nodejs.org/dist/index.json"
    $ver = ($idx | Where-Object { $_.lts } | Select-Object -First 1).version
    $zipName = "node-$ver-win-$arch"
    $zipPath = "$env:TEMP\$zipName.zip"
    Invoke-WebRequest "https://nodejs.org/dist/$ver/$zipName.zip" -OutFile $zipPath
    New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.local" | Out-Null
    Expand-Archive -Path $zipPath -DestinationPath "$env:USERPROFILE\.local" -Force
    Remove-Item $zipPath -Force
    if (Test-Path "$env:USERPROFILE\.local\node") { Remove-Item "$env:USERPROFILE\.local\node" -Recurse -Force }
    Rename-Item "$env:USERPROFILE\.local\$zipName" "$env:USERPROFILE\.local\node"
    $env:PATH = "$env:USERPROFILE\.local\node;$env:PATH"
    Write-Host "Installed Node $(node -v)"
  } catch {
    Pause-Exit "Failed to install Node.js automatically. Please install from https://nodejs.org and retry."
  }
}

# 2. Python & Modal SDK auto-setup
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) { $pyCmd = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $pyCmd) {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    Write-Host "Python not found. Installing Python 3.12 via winget..."
    winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
    $env:PATH = "$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts;$env:PATH"
  }
  $pyCmd = Get-Command python -ErrorAction SilentlyContinue
  if (-not $pyCmd) { Pause-Exit "Python 3 is required. Install it from https://python.org and retry." }
}

if (-not (Get-Command modal -ErrorAction SilentlyContinue)) {
  Write-Host "Modal CLI not found. Installing Modal SDK into .venv ..."
  & $pyCmd.Source -m venv .venv
  & "$PSScriptRoot\.venv\Scripts\pip.exe" install --quiet --upgrade pip modal
  if ($LASTEXITCODE -ne 0) { Pause-Exit "Failed to install Modal SDK." }
  Write-Host "Modal SDK installed."
}

# 3. Modal account login
if (-not (Test-Path "$env:USERPROFILE\.modal.toml")) {
  Write-Host "Modal account not configured. Opening browser to log in to Modal.com..."
  modal token new
  if ($LASTEXITCODE -ne 0) { Pause-Exit "Modal login failed." }
}

# 4. .env & Groq API keys setup
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Created .env from .env.example."
}
Load-DotEnv

if (-not $env:GROQ_API_KEY) {
  Write-Host "Enter your GroqCloud API key (from https://console.groq.com):"
  $k1 = Read-Host "   GROQ_API_KEY"
  if (-not $k1) { Pause-Exit "GROQ_API_KEY is required." }
  Set-EnvVar "GROQ_API_KEY" $k1
  $k2 = Read-Host "   Optional backup GROQ_API_KEY_2 (press Enter to skip)"
  if ($k2) { Set-EnvVar "GROQ_API_KEY_2" $k2 }
}

if (-not $env:MODAL_AUTH_TOKEN) {
  $tok = -join ((1..24) | ForEach-Object { "{0:x2}" -f (Get-Random -Maximum 256) })
  Set-EnvVar "MODAL_AUTH_TOKEN" $tok
}
Load-DotEnv

# 5. allowed_numbers.txt first-run setup
if (-not (Test-Path "allowed_numbers.txt")) {
  if (Test-Path "allowed_numbers.example.txt") { Copy-Item "allowed_numbers.example.txt" "allowed_numbers.txt" }
  else { "" | Set-Content "allowed_numbers.txt" -Encoding UTF8 }
}
$nums = @(Get-Content "allowed_numbers.txt" | ForEach-Object { ($_ -split '#')[0] -replace '\D', '' } | Where-Object { $_.Length -ge 7 })
if ($nums.Count -eq 0) {
  Write-Host "No allowed WhatsApp numbers configured yet."
  $raw = Read-Host "   Enter phone number(s) with country code (e.g. 447700900123, space/comma separated)"
  $parsed = @($raw -split '[\s,]+' | ForEach-Object { $_ -replace '\D', '' } | Where-Object { $_.Length -ge 7 })
  if ($parsed.Count -eq 0) { Pause-Exit "At least one phone number is required." }
  $header = @("# Add one WhatsApp phone number per line (with country code).", "# Lines starting with # are ignored. Changes apply immediately (no restart needed).")
  ($header + $parsed) | Set-Content "allowed_numbers.txt" -Encoding UTF8
} else {
  Write-Host "Allowed WhatsApp number(s): $($nums -join ' ')"
}
Write-Host "Tip: You can always add or remove numbers anytime in allowed_numbers.txt (no restart needed)."
Write-Host ""

# 6. Node dependencies
if (-not (Test-Path "node_modules")) {
  Write-Host "First run: installing Node packages..."
  npm install
  if ($LASTEXITCODE -ne 0) { Pause-Exit "npm install failed." }
}

# 7. Sync secrets & knowledge to Modal.com, then deploy
Write-Host "Syncing secrets & film knowledge to your Modal.com account..."
modal secret create wa-connect-secrets `
  "GROQ_API_KEY=$env:GROQ_API_KEY" `
  "GROQ_API_KEY_2=$env:GROQ_API_KEY_2" `
  "MODAL_AUTH_TOKEN=$env:MODAL_AUTH_TOKEN" `
  "REPLY_MODEL=$(if ($env:REPLY_MODEL) { $env:REPLY_MODEL } else { 'openai/gpt-oss-120b' })" `
  "SUMMARY_MODEL=$(if ($env:SUMMARY_MODEL) { $env:SUMMARY_MODEL } else { 'openai/gpt-oss-20b' })" `
  "VISION_MODEL=$(if ($env:VISION_MODEL) { $env:VISION_MODEL } else { 'qwen/qwen3.8-27b' })" `
  "STT_MODEL=$(if ($env:STT_MODEL) { $env:STT_MODEL } else { 'whisper-large-v3-turbo' })" `
  "TIMEZONE=$(if ($env:TIMEZONE) { $env:TIMEZONE } else { 'Europe/London' })" `
  "WINDOW_SIZE=$(if ($env:WINDOW_SIZE) { $env:WINDOW_SIZE } else { '15' })" `
  --force | Out-Null
if ($LASTEXITCODE -ne 0) { Pause-Exit "Modal secret sync failed." }

modal volume create wa-connect-data 2>$null | Out-Null
modal volume put wa-connect-data knowledge /knowledge --force | Out-Null
if ($LASTEXITCODE -ne 0) { Pause-Exit "Modal volume upload failed." }

Write-Host "Deploying Modal backend (CPU-only, scales to `$0 when closed)..."
$deployOut = modal deploy modal_backend/app.py 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { Write-Host $deployOut; Pause-Exit "Modal deploy failed." }
if ($deployOut -match 'https://[^\s]+\.modal\.run') {
  Set-EnvVar "MODAL_ENDPOINT_URL" $matches[0]
  Write-Host "Modal endpoint: $($matches[0])"
}

# 8. WhatsApp session prompt
if ((Test-Path "auth") -and ((Get-ChildItem "auth" -ErrorAction SilentlyContinue).Count -gt 0)) {
  $relink = Read-Host "Use current connected WhatsApp number for AI assistance, or connect a new number? [Enter = keep current / n = new number]"
  if ($relink -match '^(n|new|y|yes)$') {
    Remove-Item "auth" -Recurse -Force
    Write-Host "Old WhatsApp session cleared. A new QR code will appear shortly."
  }
}

# Keep Windows awake while CLI is running
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class PowerKeepAwake {
  [DllImport("kernel32.dll")]
  public static extern uint SetThreadExecutionState(uint esFlags);
}
"@ -ErrorAction SilentlyContinue | Out-Null
try { [PowerKeepAwake]::SetThreadExecutionState(0x80000001) | Out-Null } catch {}

Write-Host "Starting Raza-AI WhatsApp Bridge... Close this window (or Ctrl+C) to stop."
try {
  npm start
} finally {
  try { [PowerKeepAwake]::SetThreadExecutionState(0x80000000) | Out-Null } catch {}
}
Write-Host ""
Read-Host "Raza-AI stopped. Press Enter to close..." | Out-Null
