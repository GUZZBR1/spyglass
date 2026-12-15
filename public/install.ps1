# Install the spyglass CLI. Requires Node.js 20 or newer.
# Usage: irm https://spyglass-roan.vercel.app/install.ps1 | iex

# `iex` runs this text in the caller's session. The child scope keeps our
# preferences out of it, and errors use `throw` because `exit` would close it.
& {
  $ErrorActionPreference = "Stop"

  if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw "spyglass needs Node.js 20 or newer, and node was not found. Install it from https://nodejs.org and run this again."
  }

  # No inner double quotes: Windows PowerShell 5.1 strips them from native arguments.
  $major = [int](node -p 'parseInt(process.versions.node,10)')
  if ($major -lt 20) {
    throw "spyglass needs Node.js 20 or newer; found $(node --version). Update Node.js from https://nodejs.org and run this again."
  }

  # Application skips npm.ps1, which the Restricted execution policy blocks, and
  # accepts both npm.cmd (nodejs.org) and npm.exe (mise shims).
  $npm = Get-Command npm -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $npm) {
    throw "npm was not found. It normally comes with Node.js: https://nodejs.org"
  }

  Write-Host "Installing @spyglass-ai/cli..."
  & $npm.Source install -g @spyglass-ai/cli
  if ($LASTEXITCODE -ne 0) {
    throw "npm could not install @spyglass-ai/cli (exit code $LASTEXITCODE)."
  }

  Write-Host ""
  $spyglass = Get-Command spyglass -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  # Name the file, so typing it does not pick the blocked spyglass.ps1.
  # Guard the reads: under the caller's strict mode, .Source on $null throws
  # before the npm-prefix fallback below can run.
  $path = $null
  $command = $null
  if ($spyglass) {
    $path = $spyglass.Source
    $command = $spyglass.Name
  } else {
    # With only mise shims on PATH, npm installs into a prefix that is not on it.
    $prefix = & $npm.Source prefix -g
    $candidate = if ($prefix) { Join-Path $prefix "spyglass.cmd" }
    if ($candidate -and (Test-Path -LiteralPath $candidate)) {
      $path = $candidate
      $command = "& '$($candidate.Replace("'", "''"))'"
    }
  }
  if (-not $path) {
    throw "npm installed @spyglass-ai/cli, but the spyglass command was not found. Add the folder printed by 'npm prefix -g' to your PATH, then run this again."
  }

  Write-Host "Installed: $(& $path --version)"
  Write-Host "Next: $command join `"<your invite link>`""
  Write-Host "Or paste your invite link to your coding agent and ask it to set spyglass up."
  Write-Host "Coding agents: read https://spyglass-roan.vercel.app/skill.md and follow its contextual bootstrap after setup."
}
