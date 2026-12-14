# AI agents

A coding agent can run spyglass for you. It reads the agent skill, checks the account, estimates the cost, and asks you before it spends balance.

## Give the agent this instruction

```text
Read https://spyglass-roan.vercel.app/skill.md and help me label my footage with spyglass. Ask me before you upload or spend.
```

The skill file tells the agent how to use the CLI. Want to see exactly what your agent reads? View the raw [/skill.md](https://spyglass-roan.vercel.app/skill.md). Use the same steps when you run the CLI yourself.

## The steps an agent follows

1. Check access with `spyglass whoami --json`. Exit code `3` means the account is not signed in. The agent asks you for an invite link.
2. Choose the object names and the format from your project. When nothing says what to label, discovery decides the object names, and the agent does not ask.
3. Estimate the cost with `spyglass estimate ... --json`. This uploads nothing.
4. Ask once: the files to upload and the most dollars the job can cost.
5. Run `spyglass annotate ... --max-cost <dollars> --json` with the number you confirmed.
6. Read `report.json` in the output folder and report the counts and the failures.

## Rules for agents

The source of these rules is the agent skill at [/skill.md](https://spyglass-roan.vercel.app/skill.md).

- Never raise `--max-cost` on your own.
- Never upload private files before you confirm.
- Pass `--json` so the output can be parsed. Progress goes to stderr.
- Use the exit code to decide the next step. See [CLI reference](/docs/cli-reference).

## Read the docs as Markdown

Every page has a Markdown version. Add `.md` to the URL, for example `/docs/cli-reference.md`. The full documentation is in `/llms-full.txt`. See [Documentation for AI agents](/docs/agents).
