# Benchmarks

The project's measured performance, versioned with the code so any
developer or agent can answer "how long does this take, what does it
cost, and when was that last true?" without re-running experiments or
digging through PRs and chat history.

## Layout

- `latest.json` — the last validated value for each operation. This is
  the file to read before making performance claims or changes.
- `results/` — immutable history, one JSON file per measurement session
  (`YYYY-MM-DD-<slug>.json`). Never edit or delete a result; supersede
  it with a newer one. Negative results stay: they are why the code
  looks the way it does.

## Rules

1. **No number without provenance.** Every entry records the date, the
   commit or branch measured, the hardware/provider, the workload, and
   where the evidence lives (PR, run URL, report).
2. **Measured, estimated, and configured are different things.** Mark
   estimates as estimates with their basis. Limits and timeouts are
   product decisions, not measurements; they belong in code and docs,
   and only appear here when a measurement justifies changing them.
3. **Unknown is `null`, never a guess.**
4. **Before changing performance-sensitive code**, read `latest.json`.
   **After measuring**, add a result file and update `latest.json` in
   the same PR as the change the measurement validates.
5. **Spend to measure only what changed.** Local/CI tests with fake
   models first; CPU-only or small-sample runs before full jobs; never
   re-run a full annotate to validate a change that does not touch
   inference. GPU time is the startup's operating budget.

## What is tracked

Extraction, inference, end-to-end job time, cold start, throughput,
VRAM, and cost per job/image, per environment. Accuracy metrics join
when there is a benchmark of our own to report; vendor numbers (e.g.
SAM 3's published scores) are cited as vendor numbers, never as ours.
