# Changelog

## 0.5.0

- **Progress.** Commands that wait now show how far the job is: a Tetris bar at a terminal, one
  line or plain text where that cannot be drawn, and `job.progress` events in JSON Lines. The bar
  follows the frame counts the server reports, never a guess. New flag `--progress
  auto|full|compact|plain|json|none` (or `SPYGLASS_PROGRESS`).
- Human progress lines on stderr changed: they are now prefixed `[spyglass]`. The JSON events of
  0.4 are unchanged.
- A network or server error while waiting is retried on the same job, up to five times, instead of
  ending the command at once.
- Ctrl+C says that the job was not cancelled and how to resume or cancel it.
- `spyglass status` shows the stage and frame count of a running job.

## 0.4.0

Pricing moved from credits to dollars. `--max-cost <usd>` replaces `--max-credits`,
`spyglass balance` replaces `spyglass credits`, and JSON cost fields are `*_usd` / `*_micro`
(microdollars). There is no compatibility alias: an old CLI gets an upgrade hint. Video is
$0.10 per minute at 1 frame per second, images $2 per 1,000, discovery is included with
`annotate --objects auto`, standalone discovery is a flat $0.25, and you pay only for
processed frames. Exit code 4 still means budget or balance.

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
- `discover` wording. Its help now reads "list the objects in your media" (was "name the objects in
  images or video, without labeling"), and `--frames` "frames to look at, 1 to 20; standalone
  discovery is a flat $0.25". In human-readable output each object is listed as `name  (group, seen in N frame(s))`:
  several groups are separated by commas instead of `/`, and `uncategorized` is no longer printed.
  With nothing found it says "No objects discovered" (was "No concepts discovered"). JSON output,
  including the `concepts` and `categories` fields, did not change.
- Human-readable output says "objects" instead of "concepts", also in the `no_concepts` error of
  `annotate --objects auto`; the error code and the JSON message did not change.
- **Install script.** Ends with the mark, also when run as `curl ... | sh`.
