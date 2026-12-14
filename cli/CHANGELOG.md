# Changelog

## Unreleased

If a script or agent reads help text, re-read it: the wording and layout changed. Command names,
flags, JSON output, progress lines, error codes and exit codes did not, except as listed here.

- A bare `spyglass` at an interactive terminal now shows a start screen on stdout and exits `0`
  (before: help and exit `2`). Without a TTY, or with `--json`, it is still the usage error, exit `2`.
- `spyglass --help` was rewritten: description, examples, commands grouped by task, global options
  last. The top-level `Usage:` line is gone.
- Every command has a description; `join`, `estimate`, `discover` and `annotate` have examples.
- `spyglass login` with no API address points to `spyglass join`. The error `message` changed; the
  code `no_api` and exit `2` did not.
- Human-readable output says "objects" instead of "concepts".
- The Spyglass mark appears on the start screen and `--help`, only at an interactive terminal.
