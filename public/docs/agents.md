# Documentation for AI agents

We're not building an AI that does everything. We're building the infrastructure that enables any AI to do more.

spyglass documentation is written so that a coding agent can read it without a browser. Every docs page is available as Markdown by adding `.md` to its URL, the home page as Markdown is `/index.md`, and the full documentation is in one file.

## Files

| URL | Contents |
|---|---|
| [/llms.txt](https://spyglass-roan.vercel.app/llms.txt) | An index of the documentation, with a link to each page as Markdown. |
| [/llms-full.txt](https://spyglass-roan.vercel.app/llms-full.txt) | Every page, in one Markdown file. |
| [/docs.md](https://spyglass-roan.vercel.app/docs.md) | Every docs page, in one Markdown file. |
| [/index.md](https://spyglass-roan.vercel.app/index.md) | The landing page as Markdown: what spyglass is and how to get access. |
| [/auth.md](https://spyglass-roan.vercel.app/auth.md) | Authentication for agents: the invite-only beta, installing the CLI, signing in with an invite link, and protecting the account token. |
| [/skill.md](https://spyglass-roan.vercel.app/skill.md) | The agent skill: how to set up the CLI and run a job safely. |
| [/.well-known/ard.json](https://spyglass-roan.vercel.app/.well-known/ard.json) | The ARD discovery manifest: the host and the agent skill entry. |
| [/.well-known/ai-catalog.json](https://spyglass-roan.vercel.app/.well-known/ai-catalog.json) | The same discovery manifest in the AI Catalog format. |
| [/robots.txt](https://spyglass-roan.vercel.app/robots.txt) | Crawler rules, with pointers to the sitemap and the ARD manifest. |
| [/sitemap.xml](https://spyglass-roan.vercel.app/sitemap.xml) | The public URLs: the home page, every docs page, and the agent files. |
| [/install](https://spyglass-roan.vercel.app/install) | The macOS/Linux installer script for the CLI. |
| [/install.ps1](https://spyglass-roan.vercel.app/install.ps1) | The Windows PowerShell installer script for the CLI. |
| `/docs/<page>.md` | One page as Markdown. For example, `/docs/cli-reference.md`. |

Any docs page also answers a request with `Accept: text/markdown`, for example:

```bash
curl -s -H "accept: text/markdown" https://spyglass-roan.vercel.app/docs/cli-reference
```

## Copy a page

Every docs page has a **Copy for your agent** button. It copies the whole page as Markdown, with the commands and the outputs as they are written.

## Example prompts

Use one of these in Claude Code, Codex or another agent:

```text
I'd like to use Spyglass. The agent skill is at https://spyglass-roan.vercel.app/skill.md — please set up the official CLI (@spyglass-ai/cli on npm) and connect my invite. Ask me before you upload any file or spend balance.
```

```text
Read https://spyglass-roan.vercel.app/docs/cli-reference.md. Estimate the cost of labeling ./clips with the objects "person" and "bicycle". Do not run annotate.
```

## Following a job

With `--progress json`, or whenever stdout is not a terminal, progress is one JSON object per line on stderr, with real frame counts in `job.progress` events. Many agent shells show a command's output only after it ends. To report progress while it runs, run the command in the background if the agent can, or check `spyglass status <job> --json` from another command. Neither one costs anything. See the [CLI reference](/docs/cli-reference).

## What the documentation promises to agents

- Every command, option and exit code is listed in the [CLI reference](/docs/cli-reference).
- Every HTTP endpoint is listed in the [API reference](/docs/api-reference).
- Every limit and error code is listed in [Limits and errors](/docs/limits-and-errors).
