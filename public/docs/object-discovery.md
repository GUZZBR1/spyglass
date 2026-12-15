# Object discovery

You do not have to name the objects. Point spyglass at a video or images and it discovers what is there, then labels it.

## Discover concepts

```bash
spyglass discover ./video.mp4 --max-cost 0.25
```

Discovery samples up to 20 frames (about one per minute of video), names the objects in each, and returns the concepts ranked by how many sampled frames they appear in, with their category and example phrases. Ambiguous concepts are verified visually; ones that are not actually present are dropped, and each concept is marked `verified` true or null.

Discovery is a flat $0.25 per execution when it finds objects, sampling up to 20 frames, $0 when it finds nothing, and included by default:
annotate from the returned `discovery_id` within 24 hours and the fee is refunded, with the
uploaded media reused (no second upload). `--standalone` pays the fee with no refund; an
abandoned discovery still pays it.

## Choose the classes yourself (agent-guided)

```bash
spyglass discover ./video.mp4 --max-cost 0.25 --json
spyglass annotate --discovery-id job_x --objects "bus,car" --max-cost 0.50 --output ./dataset
```

The discover output carries structured `candidates` (aliases, categories, frames seen,
example phrases, verified state and advisory warnings), `suggested` (the current top-10
ranking `--objects auto` uses), `experimental_suggestion` (a warnings-first heuristic
inspired by an offline sanity ranking, not an exact reproduction of it; it does not
replace `suggested`), `max_classes`, `reusable` with `reusable_unavailable_reason` and
`linked_annotate_job_id`, and `expires_at`. Pick up to 10 classes with your project's context — you may add concepts
discovery did not find — then annotate from the `discovery_id` with no input. One discovery
backs one live or completed annotate job.

## Label without naming

```bash
spyglass annotate ./video.mp4 --objects auto --frames 500 --max-cost 1.00
```

`--objects auto` runs discovery first, takes the top concepts, and labels the dataset with them. Discovery is included with annotation (up to 20 sampled frames, within a per-account daily limit): the $0.25 is held up front and refunded when the annotation completes, fails, times out, or is cancelled after queueing — but not when it is cancelled while still uploading, because discovery was already delivered, so that run costs $0.25. One `--max-cost` covers hold plus labeling; if it cannot, nothing runs and nothing is charged.

## Estimate first

```bash
spyglass estimate ./video.mp4 --objects auto --frames 500
```

The estimate shows the discovery maximum, the labeling maximum, and the total. It uploads nothing.

Four numbers, kept separate everywhere (estimate `budget` fields): the **final cost**, the
**upfront amount** taken from balance, the **balance temporarily required**, and the
**conditional refund**. Example: annotation priced at $0.10 after included discovery —
discovery takes $0.25 upfront, annotation reserves $0.10 before the refund lands, so $0.35
of balance is temporarily required, then $0.25 is refunded when the linked annotate settles
(completes, fails, or is cancelled after starting; not if cancelled while uploading, and
not if discovery is abandoned) and the final cost is $0.10. `--max-cost` caps the upfront
amount one command may take: `discover --max-cost 0.25` authorises that upfront fee, and
`annotate --discovery-id ... --max-cost <cap>` caps the annotate leg with the refund on
top. Before starting the flow, estimate it whole (`estimate <input> --objects auto` prices
both legs even if you then choose classes yourself) and do not start if the temporarily
required total exceeds what the user authorised having taken from balance, even when the
final cost is lower.

`expires_at` is when authorisation to start a new annotate from a discovery ends (24 hours
after creation). The discovery's inputs themselves live longer when needed: an annotate
started in time keeps them until it finishes plus the retention window, so a job queued
near expiry is never stranded by the purge.
