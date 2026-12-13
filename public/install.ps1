# Install the Spyglass CLI. Requires Node.js 20 or newer.
# Usage: irm https://spyglass-roan.vercel.app/install.ps1 | iex
$ErrorActionPreference = "Stop"

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Write-Host "Spyglass needs Node.js 20 or newer, and node was not found."
  Write-Host "Install it from https://nodejs.org and run this again."
  exit 1
}

$major = [int](node -p 'process.versions.node.split(".")[0]')
if ($major -lt 20) {
  Write-Host "Spyglass needs Node.js 20 or newer; found $(node --version)."
  Write-Host "Update Node.js from https://nodejs.org and run this again."
  exit 1
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  Write-Host "npm was not found. It normally comes with Node.js: https://nodejs.org"
  exit 1
}

Write-Host "Installing @spyglass-ai/cli..."
npm install -g @spyglass-ai/cli
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
$version = spyglass --version 2>$null
Write-Host "Installed: $(if ($version) { $version } else { 'spyglass' })"
Write-Host 'Next: spyglass join "<your invite link>"'
Write-Host "Or paste your invite link to your coding agent and ask it to set Spyglass up."
