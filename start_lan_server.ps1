<#
.SYNOPSIS
    One-click launcher for team-brain-mcp LAN server (streamable-http) via uv.
.DESCRIPTION
    Auto-runs setup.ps1 if needed, detects local LAN IPv4 address,
    prints client JSON, and starts HTTP server.
#>
param(
    [int]$Port = 8765,
    [string]$DataDir = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path $PSScriptRoot).Path
Set-Location $RepoRoot

function Resolve-UvPath {
    $cmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe",
        "$env:USERPROFILE\.local\bin\uv.exe",
        "$env:USERPROFILE\.cargo\bin\uv.exe"
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    $pkg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter "uv.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pkg) { return $pkg.FullName }
    return $null
}

$UvExe = Resolve-UvPath
if (-not $UvExe -or -not (Test-Path (Join-Path $RepoRoot ".venv\Scripts\team-brain-mcp.exe"))) {
    & (Join-Path $RepoRoot "setup.ps1") -SkipTests
    $UvExe = Resolve-UvPath
}

$ActiveDataDir = if ($DataDir) { (Resolve-Path $DataDir).Path } else { $RepoRoot }

$lanIp = "127.0.0.1"
try {
    $detected = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.PrefixOrigin -ne "WellKnown" } |
        Select-Object -First 1 -ExpandProperty IPAddress
    if ($detected) { $lanIp = $detected }
} catch {}

Write-Host "=== Starting team-brain-mcp LAN Server (uv) ===" -ForegroundColor Cyan
Write-Host "Data Dir            : $ActiveDataDir"
Write-Host "Client MCP URL      : http://${lanIp}:${Port}/mcp" -ForegroundColor Green
Write-Host ""
Write-Host "Team member JSON config:" -ForegroundColor Yellow
@"
{
  "mcpServers": {
    "team-brain-mcp": {
      "type": "http",
      "url": "http://${lanIp}:${Port}/mcp"
    }
  }
}
"@ | Write-Host -ForegroundColor Yellow
Write-Host ""

& $UvExe run --no-sync team-brain-mcp --transport streamable-http --host 0.0.0.0 --port $Port --data-dir $ActiveDataDir
