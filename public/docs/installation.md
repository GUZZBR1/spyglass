# Installation

Install the `spyglass` command on Linux, macOS or Windows with Node.js 20 or newer.

## Requirements

- Node.js 20 or newer. Check with `node --version`.
- npm, which comes with Node.js.
- An invite link. See [Authentication](/docs/authentication).

## Install the CLI

On macOS or Linux:

```bash
curl -fsSL https://spyglass-roan.vercel.app/install | sh
```

On Windows, in PowerShell:

```powershell
irm https://spyglass-roan.vercel.app/install.ps1 | iex
```

The script checks your Node.js version and installs the CLI with npm. If you prefer npm directly:

```bash
npm install -g @spyglass-ai/cli
```

Check the install:

```bash
spyglass --version
```

```text
0.2.x
```

### `spyglass: command not found` after installing

npm's global bin folder is not always on `PATH` (custom prefix, version-manager
shims, non-login shells), so the install can succeed while the command stays
unreachable. Either add the folder to `PATH`:

```bash
export PATH="$(npm prefix -g)/bin:$PATH"
```

or run the CLI through npx, which reads the same saved sign in:

```bash
npx @spyglass-ai/cli --version
```

## Update

Run the same install command again. It is safe to re-run; npm replaces the installed version.


## Uninstall

```bash
npm uninstall -g @spyglass-ai/cli
```

Uninstalling the package does not delete your saved sign in. Run `spyglass logout` first to revoke the token. See [Configuration](/docs/configuration) for where the sign in is stored.

## Point the CLI at the API

The CLI needs an API address. `spyglass join` sets it from the invite link. You can also set it yourself:

```bash
export SPYGLASS_API="https://spyglass-api.reforma-ai-lucas-coimbra.workers.dev"
```

The API address must use `https`. The only exception is `localhost` and `127.0.0.1`, for local testing.
