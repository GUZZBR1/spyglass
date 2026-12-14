# Changelog

## 0.4.0

If a script or agent reads help text, re-read it: the wording and layout changed. Command names,
flags, JSON output, progress lines, error codes and the exit codes of work commands did not.

- **Mark.** The logo's four squares in lilac (`#AFA6FC`, or color 147 without truecolor) with the
  name and tagline, on the start screen, at the top of `--help` and at the end of the install
  script. Only for a person at a terminal: no drawing and no ANSI without a TTY or with `--json`;
  no color with `NO_COLOR` or `TERM=dumb`.
- **Start screen.** A bare `spyglass` at a terminal shows the next steps on stdout and exits `0`
  (before: help and exit `2`). Without a TTY, or with `--json`, it is still the usage error, exit `2`.
  On narrow terminals each command moves under its label, uncut.
- **Help.** New description, examples first, commands grouped by task, global options last, a
  description for every command and limits on the flags. The top-level `Usage:` line is gone.
- `spyglass login` with no API address points to `spyglass join`. The error `message` changed; the
  code `no_api` and exit `2` did not.
- Human-readable output says "objects" instead of "concepts".
- **Install script.** Ends with the mark, also when run as `curl ... | sh`.
