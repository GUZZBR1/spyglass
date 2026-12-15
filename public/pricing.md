# Pricing

spyglass is in **private beta, by invitation only**. There are **no payments
and no checkout** yet: you cannot buy balance or pay by card. Invited accounts
receive free processing balance (below), and every price on this page is
charged against that balance.

**Know the cost before you run. Never pay for failed jobs. Never spend more
than you authorize.**

## Unit prices

All amounts are in US dollars (USD). The API accounts in microdollars
(`micro_usd`): 1 USD = 1,000,000 microdollars.

| Item | Price | Unit | Microdollars |
|---|---|---|---|
| Video annotation | $0.10 per minute at 1 FPS ($6.00 per hour) | per produced frame, `ceil(frames * 5000 / 3)` | 100,000 per minute at 1 FPS |
| Image annotation | $2.00 per 1,000 images ($0.002 each) | per produced image | 2,000 per image |
| Object discovery with `annotate --objects auto` | Included ($0 net) | up to 20 sampled frames | 0 net (see hold below) |
| Standalone `spyglass discover` | $0.25 flat per execution when it finds objects; $0 when it finds nothing | per execution, any number of sampled frames up to 20 | 250,000, or 0 when empty |
| Failed, cancelled or timed-out job | $0 | per job | 0 |

Video density scales linearly: 2 FPS is $0.20 per minute, 0.5 FPS is $0.05
per minute. You pay only for processed frames/images that are actually
produced.

Cancelling a job costs $0 in any state — uploading, queued or processing.
The reserved amount is released in full. Frames of a job cancelled after
queueing may still count toward service usage caps, but no money is charged.

## Four numbers that are not the same thing

1. **Unit price** — the table above: $0.10 per minute of video at 1 FPS,
   $2.00 per 1,000 images, $0.25 for a standalone discovery that finds
   objects.
2. **Promotional balance** — each invited account receives **$20.00**
   (20,000,000 microdollars) of free processing balance. This is not a price
   and not unlimited use: it is a finite balance that job costs are charged
   against, and it cannot be bought or topped up while there are no payments.
3. **Maximum authorized cost** — every job runs under a ceiling you set with
   `--max-cost <dollars>` (API: `max_cost_micro`). The job's maximum is
   reserved from your balance when it starts, and a job **never costs more
   than the maximum you authorized**. If the estimate exceeds your ceiling,
   nothing runs and nothing is charged. For `annotate --objects auto`, the
   ceiling must also cover a $0.25 discovery hold that is refunded when the
   annotation completes, so the net maximum is the annotation alone.
4. **Actual (settled) cost** — what you finally pay: only the frames/images
   actually produced, at the unit prices above. The unused part of the
   reservation is released. A job that fails, is cancelled or times out
   settles at $0.

## The server is the price authority

This page is a readable copy; the API is the authority. Authenticated
responses return the current prices directly:

- `POST /v1/estimates` returns `max_cost_micro`, your balance, and the full
  `pricing` object — without reserving or charging anything.
- `GET /v1/balance` returns `balance_micro`, `balance_usd`, the `pricing`
  object, and recent ledger entries.

The CLI mirrors this: `spyglass estimate` prints the most a job can cost
before you spend anything, and `spyglass balance` prints your balance and the
unit prices. If this page and an API response ever disagree, trust the API
response.

## Access

Private beta, invite only, no public checkout. How access and authentication
work: [/auth.md](/auth.md). Human-readable pricing guide with examples:
[/docs/pricing](/docs/pricing). How discovery works:
[/docs/object-discovery](/docs/object-discovery).
