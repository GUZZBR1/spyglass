# spyglass authentication for agents

This file is the complete starting point for an agent that has been given a
spyglass invite link. It explains how to install the official CLI, sign in,
protect the account token, and run a first job without spending more than the
user approved.

After agent-led setup, read [the agent skill](https://spyglass-roan.vercel.app/skill.md)
and follow its local, read-only contextual bootstrap when workspace access is authorized.
Installation alone does not run the bootstrap. Check permission before sending project
metadata to the API, uploading media, or spending.

## Access is invite-only

spyglass is in private beta. Accounts are created by invitation only; there is
no self-service registration, and installing the CLI does not create an
account.

If the user has not given you an invite link, stop. Point them to the access
request on the home page, <https://spyglass-roan.vercel.app/>, and do not
promise that access will be granted or when. Access requests may be closed:
if the home page says requests are closed, there is no other route and no
waitlist. Do not invent an invite, an account, or another registration route.

If the user has given you an invite link, opening it shows onboarding
instructions on the API host. You do not need to open it in a browser to sign
in: pass the whole link to the CLI as described below.

## 1. Install the official CLI

Requirements: Node.js 20 or newer and npm.

The official npm package is `@spyglass-ai/cli`. It installs one command,
`spyglass`. Install it globally:

```bash
npm install -g @spyglass-ai/cli
```

Or use the installer served by the site (macOS and Linux):

```bash
curl -fsSL https://spyglass-roan.vercel.app/install | sh
```

On Windows, in PowerShell:

```powershell
irm https://spyglass-roan.vercel.app/install.ps1 | iex
```

The installer checks the Node.js version and installs the same npm package.
Verify the result:

```bash
spyglass --version
```

Install only the official package named above. A similarly named package is
not spyglass.

## 2. Sign in with the invite link

```bash
spyglass join "<invite link>"
```

An invite link has the form:

```text
https://<api-host>/join#inv_...
```

- The part after `#`, starting with `inv_`, is the invite itself. Keep the
  whole link quoted so the shell passes it intact.
- The host in the link is the API address. `join` derives the API address
  from it, exchanges the invite for an account token, and saves both. You
  normally do not need to configure the API address yourself.
- The current production API base is
  `https://api.spyglass-ai.workers.dev`.
- The invite link is a secret. Never share it, repeat it in the conversation,
  write it to a project file, commit it, or put it in a log. Do not send the
  fragment to any other service.

Then confirm who you are signed in as and what balance is available:

```bash
spyglass whoami
spyglass balance
```

Exit code 3 from a spyglass command means the CLI is not signed in. Ask the
user for their invite link and run `join`; without one, stop as described
above.

## Alternative: browser login with a device code

If the user prefers to type the invite code in a browser, use `login`. Unlike
`join`, it cannot derive the API address from a link, so the CLI must already
know it: set `SPYGLASS_API` or pass `--api <url>`.

```bash
export SPYGLASS_API="https://api.spyglass-ai.workers.dev"
spyglass login
```

The CLI prints a URL and a short code. The user opens the URL, checks that
the code matches the terminal, and enters the invite code — the `inv_...`
part of their invite link. The code expires after 10 minutes. This still
requires an invite; it is not open registration.

## The account token

Signing in gives the CLI a bearer token for the account. HTTP requests send
it as:

```text
Authorization: Bearer <token>
```

There are no scopes and no narrower permissions: the token is a credential
for the whole account, including its balance and jobs. spyglass does not
offer an OAuth flow for this beta — there is no client registration, client
secret, or scope list to look for. Treat the token like a password:

- Never paste it into source code, a prompt, an issue, a log, or a commit.
- Never print it to check whether it exists; `spyglass whoami` answers that.
- If it may have leaked, revoke it as described under "Check and revoke"
  below. Signing in again only adds a new token; it does not revoke the
  leaked one.

### Where the token is stored

`join` and `login` save the API address and token in:

```text
~/.config/spyglass/config.json
```

(`$XDG_CONFIG_HOME/spyglass/config.json` when `XDG_CONFIG_HOME` is set.) The
directory is created with permissions `0700` and the file with `0600`, so
only your user can read it. A saved token is sent only to the API that issued
it.

### Tokens in CI

In CI, supply both values through the CI secret store — no browser and no
config file are needed:

```bash
export SPYGLASS_API="https://api.spyglass-ai.workers.dev"
export SPYGLASS_TOKEN="<token>"
spyglass balance
```

`SPYGLASS_TOKEN` takes precedence over a saved token. Keep it out of source
control and build logs, exactly like any other account secret.

### Check and revoke

```bash
spyglass whoami    # print the account email
spyglass balance   # print the balance and pricing
spyglass logout    # revoke the presented token on the server, delete the local config
```

`logout` revokes only the token it presents — the saved local token, or
`SPYGLASS_TOKEN` when that is set — so that token stops working everywhere,
not just on this machine. It does not revoke any other token on the account.
If a leaked token is not the local one (a CI secret or another machine's
token, say) and you still hold its value, present that value through
`SPYGLASS_TOKEN` from the secret store and run `logout`; note that `logout`
also deletes the local config, so sign in again afterwards. If you no longer
hold the leaked token's value, there is no self-service way to list or revoke
it: signing in again adds a new token and leaves the leaked one working.
Uninstalling the CLI package does not revoke anything; run `logout` first.

## 3. Run a first job within an approved budget

Before estimating, ensure the user permits disclosure of file basenames and sizes, class names
and job settings to the configured Spyglass API. Workspace access alone does not imply this
permission; if it is unclear, ask first. `estimate` sends those metadata but no file contents,
and prints the most the job can cost:

```bash
spyglass estimate ./video.mp4 --objects "person,bicycle" --format <project-format> --frames 100 --json
```

Choose `--format` from the project (`coco`, `yolo`, or `yolo-seg`) and
repeat the input, objects, format, and frame count exactly in the annotate
command; an estimate without the format does not validate it.

Show the user the plan — what will be uploaded, which objects, how many
frames, the maximum cost from the estimate, and where the dataset will land —
and get their approval for that budget and upload. Then annotate with the
same flags and the approved maximum as the ceiling:

```bash
spyglass annotate ./video.mp4 --objects "person,bicycle" --format <project-format> --frames 100 --max-cost <approved-max-usd> --output ./dataset --json
```

Never raise `--max-cost` on your own, and never spend more than the user
authorized. If nothing in the project names the objects, `--objects auto`
discovers them and labels in one run; the agent skill explains when to use
it and how to report results.

## Read next

- Agent skill: <https://spyglass-roan.vercel.app/skill.md>
- Authentication docs: <https://spyglass-roan.vercel.app/docs/authentication.md>
- API reference: <https://spyglass-roan.vercel.app/docs/api-reference.md>
- Pricing: <https://spyglass-roan.vercel.app/docs/pricing.md>
- Installation: <https://spyglass-roan.vercel.app/docs/installation.md>
- Configuration: <https://spyglass-roan.vercel.app/docs/configuration.md>
