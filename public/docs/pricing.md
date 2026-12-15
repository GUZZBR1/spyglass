# Pricing

**Know the cost before you run. Never pay for failed jobs. Never spend
more than you authorize.**

spyglass is priced in dollars. Video is **$0.10 per minute** at 1 frame per
second ($6.00 per hour); images are **$2.00 per 1,000**. Object discovery is
included with annotation. The service is in private beta with no payments
yet: invites grant **$20.00 of free processing balance by default** (an
individual invite may grant a different amount).

## How charging works

- You pay only for processed frames. A 10-minute video sampled at 1 FPS is
  600 frames and costs $1.00; sampled at 0.5 FPS it is 300 frames and costs
  $0.50. Density scales the price linearly: 2 FPS is $0.20 per minute.
- Images are $0.002 each: 1,000 images cost $2.00.
- When a job is created, its estimated maximum — the most the requested
  frames/images can produce — is reserved from your balance; it settles for
  what it produced and the difference is released. `--max-cost` is the
  ceiling you authorize, not the amount reserved or charged, and a job never
  costs more than that ceiling.
- A job that fails costs $0. A job is never charged twice: running the same
  `annotate` command again resumes the same job.
- One job currently takes at most 2,000 frames, so at 1 FPS a single job
  covers about 33 minutes of video. Split longer footage across jobs for now.

## Object discovery

You do not have to name the objects. Discovery samples frames from your
footage and names what is there:

- With `annotate --objects auto`, discovery is included: up to 20 sampled
  frames, within a per-account daily cap on included discovery. Its $0.25 is
  held up front and refunded when the annotation completes, fails, times out,
  or is cancelled after queueing, so the net cost is then the annotation
  alone; one `--max-cost` authorizes the whole run. The one exception:
  cancelling the annotation while it is still uploading does not refund the
  hold — discovery was already delivered — so that run costs $0.25.
- Standalone `spyglass discover` is a flat $0.25 when it finds objects, and $0 when it finds nothing.
- `spyglass estimate --objects auto` prints the maximum before you spend
  anything.

See [Object discovery](/docs/object-discovery).

## Check before you spend

`estimate` uploads nothing and prints the most dollars the job can cost:

```bash
spyglass estimate ./video.mp4 --objects "hand" --frames 200
```

```text
Up to $0.34. Balance: $20.00. You pay only for processed frames.
```

Then run `annotate` with a ceiling at or above that number:

```bash
spyglass annotate ./video.mp4 --objects "hand" --frames 200 --max-cost 0.50
```

## Check your balance

```bash
spyglass balance
```

```text
$20.00 balance (video $0.10/min at 1 FPS, images $2 per 1,000)
```

The output also lists recent ledger entries when you use `--json`.

## Cancel

Cancelling a job costs $0 in any state — uploading, queued or processing —
and its own reservation is released in full. Frames of a job cancelled after
queueing may still count toward service usage caps, but no money is charged
for the job itself. A job that fails or times out also costs $0. The one
exception is the discovery hold above: cancelling an
`annotate --objects auto` run while it is still uploading does not refund
the $0.25 hold, because discovery was already delivered. See
[Batch processing](/docs/batch-processing).
