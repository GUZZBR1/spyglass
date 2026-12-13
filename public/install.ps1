# Install the Spyglass CLI. Requires Node.js 20 or newer.
# Usage: irm https://spyglass-roan.vercel.app/install.ps1 | iex

# `iex` runs this text in the caller's session. The child scope keeps our
# preferences out of it, and errors use `throw` because `exit` would close it.
& {
  $ErrorActionPreference = "Stop"

  if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw "Spyglass needs Node.js 20 or newer, and node was not found. Install it from https://nodejs.org and run this again."
  }

  # No inner double quotes: Windows PowerShell 5.1 strips them from native arguments.
  $major = [int](node -p 'parseInt(process.versions.node,10)')
  if ($major -lt 20) {
    throw "Spyglass needs Node.js 20 or newer; found $(node --version). Update Node.js from https://nodejs.org and run this again."
  }

  # Call the .cmd shims: the Restricted execution policy blocks npm.ps1 and spyglass.ps1.
  if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw "npm was not found. It normally comes with Node.js: https://nodejs.org"
  }

  Write-Host "Installing @spyglass-ai/cli..."
  npm.cmd install -g @spyglass-ai/cli
  if ($LASTEXITCODE -ne 0) {
    throw "npm could not install @spyglass-ai/cli (exit code $LASTEXITCODE)."
  }

  Write-Host ""
  $version = if (Get-Command spyglass.cmd -ErrorAction SilentlyContinue) { spyglass.cmd --version }
  Write-Host "Installed: $(if ($version) { $version } else { 'spyglass' })"
  Write-Host 'Next: spyglass.cmd join "<your invite link>"'
  Write-Host "Or paste your invite link to your coding agent and ask it to set Spyglass up."
}
