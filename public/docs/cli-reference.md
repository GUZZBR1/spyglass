# CLI reference

The `spyglass` command runs jobs on spyglass servers. It reads your files, uploads them, and downloads the dataset.

```bash
spyglass <command> [options]
```

## Global options

| Option | Effect |
|---|---|
| `--api <url>` | The API address. Overrides `SPYGLASS_API` and the saved address. |
| `--json` | Print JSON. This is automatic when stdout is not a terminal. Results and errors are one JSON object on stdout; progress is JSON Lines on stderr. |
| `--no-json` | Print human text, even when the output is piped. |
| `--version` | Print the version. |
| `--help` | Print the help for a command. |

`limits`, `doctor`, `--no-json` and automatic JSON need CLI 0.2.1 or newer. Check with `spyglass --version`.

## Account

| Command | Does |
|---|---|
| `join <link>` | Signs this machine in with an invite link. |
| `login` | Signs in through the browser. Prints a URL and a code. |
| `whoami` | Prints the account email. |
| `credits` | Prints the balance and the recent ledger entries. |
| `logout` | Revokes the token and deletes the saved config. |
| `limits` | Prints the balance and the active jobs. |
| `doctor` | Checks the version, the API and the login. |

## Jobs

| Command | Does |
|---|---|
| `estimate <input>` | Prints the most credits a job can use. Uploads nothing. |
| `annotate <input>` | Uploads, runs the job, and downloads the dataset. |
| `discover <input>` | Names the objects in sampled frames, without labeling. Costs 10 credits per frame. |
| `jobs` | Lists the 20 most recent jobs. |
| `status <job>` | Prints the state of a job. |
| `download <job>` | Waits for the job, up to 90 minutes (45 before CLI 0.2.1), then downloads the dataset. |
| `cancel <job>` | Cancels a job. Free while uploading. Charged once queued. |

## Options for `estimate` and `annotate`

| Option | Default | Meaning |
|---|---|---|
| `--objects <list>` | Required | Comma-separated object names, 1 to 10 distinct names, or `auto` to discover them. |
| `--format <format>` | `coco` | `coco`, `yolo` or `yolo-seg`. |
| `--frames <n>` | `100` | The most images for a job that contains video, still images included. Maximum 2,000. |
| `--interval <seconds>` | None | Time between video frames. |
| `--dedup <difference>` | None | Drop near-identical video frames. Lower values drop fewer frames. |
| `--discover-frames <n>` | `20` | Only with `--objects auto`. Frames to sample for discovery, 1 to 20, at 10 credits each. |

## Options for `annotate` only

| Option | Default | Meaning |
|---|---|---|
| `--max-credits <n>` | Required | The job never uses more than this. |
| `--output <dir>` | `./dataset` | Where to write the dataset. The folder must be empty or missing. |
| `--no-wait` | Off | Submit the job and return at once: the job ID in human mode, the full job object in JSON mode. With `--objects auto`, discovery still runs first, and the object also has `discovered_objects`. |

## Options for `download`

| Option | Default | Meaning |
|---|---|---|
| `--output <dir>` | `./dataset` | Where to write the dataset. The folder must be empty or missing. |

## Discover

`discover` samples frames from the input and names the objects it finds. It labels nothing and makes no dataset. `annotate --objects auto` runs the same discovery before it labels.

```bash
spyglass discover ./video.mp4 --frames 10 --max-credits 100
```

| Option | Default | Meaning |
|---|---|---|
| `--frames <n>` | `20` | Frames to sample, 1 to 20. Each sampled frame costs 10 credits. |
| `--max-credits <n>` | Required | The job never uses more than this. |
| `--no-wait` | Off | Submit the job and return at once: the job ID in human mode, the full job object in JSON mode, without the concepts. |

If the input includes a video, the job reserves 10 credits times `--frames`, so `--max-credits` must cover that. For still images only, it reserves 10 credits times the smaller of `--frames` and the number of images. You are charged for the frames actually sampled, and the rest of the reservation is released.

With waiting, the output is the job with two more fields: `credits_used`, and `concepts`, the names found. `concepts` is ranked by `frames_seen`, highest first. Each concept has:

- `name`: the object name.
- `categories`: how many times each category label was given to the name, such as `{"animal": 3}`. It can be empty.
- `frames_seen`: the number of sampled frames where the name was found.
- `example_phrases`: up to three words or phrases from the frame captions that gave the name.
- `frame_indices`: the 0-based positions of the sampled frames where the name was found.
- `verified`: `true` when the name was checked against the frame and found, or `null` when it was not checked or the check was inconclusive. Only ambiguous names are checked, such as a name with two categories. A name is removed only when every frame it was found in was checked, and none of them showed it.

Cost errors:

- `over_max_cost` (exit 4): the job can use more than `--max-credits`. Nothing is reserved or charged.
- `insufficient_credits` (exit 4): the balance is below what the job can use. Nothing is charged.
- `limit_reached` (exit 1): a daily or monthly service budget is used up, or 4 jobs are already active. Nothing is charged.
- `bad_frames` (exit 2): `--frames` is not from 1 to 20.

## JSON output

With `--json`, or when stdout is not a terminal, each command prints one JSON object. The values in these examples are examples, to show the field names and types. They are not real results.

### Estimate

`estimate` prints the answer from the API. Without `--objects auto`:

```json
{
  "max_credits": 100,
  "balance": 500,
  "affordable": true,
  "config": {
    "kind": "annotate",
    "objects": ["hand", "screwdriver"],
    "format": "yolo",
    "frames": 100,
    "dedup": null,
    "interval": null
  }
}
```

`max_credits` is the most the job can use, `balance` is the account balance, and `affordable` is true when the balance covers `max_credits`. `config` is the job the API would create. Its `frames` is the number of images the job reserves for, at one credit each.

With `--objects auto`, the estimate covers both steps:

```json
{
  "discover_max_credits": 200,
  "annotate_max_credits": 100,
  "max_credits": 300,
  "balance": 500,
  "affordable": true
}
```

`max_credits` is the sum of `discover_max_credits` and `annotate_max_credits`.

### Annotate

`annotate` waits for the job, downloads the dataset, and prints the job with these fields added: `output` (the absolute path of the dataset folder), `credits_used` (the `used` value of the annotation job), and `elapsed_seconds` (whole seconds for the command). With `--objects auto` it also has `discovered_objects`, the names that were labeled. Discovery credits are not in `credits_used`; they appear in the `discovered` event below.

The job fields are `id`, `state`, `reserved`, `used`, `error`, `config`, `report`, `created_at` and `updated_at`. The times are Unix seconds. `report` is the report.json object described in [Dataset generation](/docs/dataset-generation). With `--no-wait` in JSON mode, the job is printed when it is created, with `used` and `report` still null.

Example values for `spyglass annotate ./clip.mp4 --objects auto --discover-frames 5 --frames 3 --max-credits 100`:

```json
{
  "id": "job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c",
  "state": "completed",
  "reserved": 3,
  "used": 3,
  "error": null,
  "config": {
    "kind": "annotate",
    "objects": ["hand", "screwdriver"],
    "format": "yolo",
    "frames": 3,
    "dedup": null,
    "interval": null
  },
  "report": {
    "images": 3,
    "objects": 5,
    "objects_per_class": {
      "hand": 4,
      "screwdriver": 1
    },
    "images_without_detections": [],
    "failures": [],
    "near_duplicates_removed": 0,
    "seconds_total": 38.6,
    "seconds_inference": 21.9,
    "device": "cuda",
    "limitations": [
      "Annotations come from a model and were not reviewed by a person.",
      "No detection does not prove an object is absent.",
      "Each frame is annotated on its own; objects are not tracked across frames.",
      "data.yaml uses the same images for train and val; split by source before evaluating."
    ]
  },
  "created_at": 1765720000,
  "updated_at": 1765720041,
  "output": "/home/user/dataset",
  "credits_used": 3,
  "elapsed_seconds": 75,
  "discovered_objects": ["hand", "screwdriver"]
}
```

### Progress events

Progress goes to stderr. When stdout is not a terminal, or with `--json`, each event is one JSON object on its own line (JSON Lines), with `event` first and then the fields listed here. In a terminal it is plain text.

- `login`: `spyglass login` is waiting for approval. Fields: `verification_url` (open it in a browser) and `user_code` (the code to check there).
- `job_reserved`: the job is created and its credits are reserved. Fields: `job` and `max_credits` (the credits reserved).
- `upload_part`: one part of a file larger than 50 MiB is uploaded. Fields: `file`, `part` (counting from 1) and `parts` (the total).
- `uploaded`: a file is uploaded. Fields: `files` (done so far) and `total` (files in the job).
- `job_state`: the job state changed while waiting. Fields: `job` and `state`.
- `download`: the dataset download reached a multiple of 50 files, or the last file. Fields: `files` (done so far) and `total`.
- `discovered`: `annotate --objects auto` finished discovery. Fields: `job` (the discovery job), `objects` (the names to label) and `credits_used` (the credits discovery used).
- `downloading`: a direct media link is fetched to this machine before the upload. Fields: `file` (the file name).
- `results_expired`: the results of an earlier job with the same settings were deleted, so a new job starts and uses credits again. Fields: `job` (the expired job).
- `rate_limited`: the API answered 429 to a read request, and the CLI waits and retries, up to three times. Fields: `wait_seconds`, always 30.

Example values, one event per line:

```json
{"event":"login","verification_url":"https://api.example.com/activate?code=KQNT7H3W","user_code":"KQNT7H3W"}
{"event":"job_reserved","job":"job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c","max_credits":100}
{"event":"upload_part","file":"clip.mp4","part":1,"parts":2}
{"event":"uploaded","files":1,"total":1}
{"event":"job_state","job":"job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c","state":"processing"}
{"event":"download","files":50,"total":412}
{"event":"discovered","job":"job_9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d","objects":["hand","screwdriver"],"credits_used":50}
{"event":"downloading","file":"clip.mp4"}
{"event":"results_expired","job":"job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c"}
{"event":"rate_limited","wait_seconds":30}
```

## JSON errors

An error prints one JSON object on stdout, and the process exits with the code in the table below. `error` has `code` and `message`, plus `hint` and `next` when the CLI has them; a key with no value is left out. `job` is at the top level and appears only when a job is involved. A bad command line has the code `usage` and the hint `Run spyglass --help for usage.`, and exits with 2.

Example values, a request over `--max-credits`:

```json
{
  "error": {
    "code": "over_max_cost",
    "message": "This job can use 300 credits, above the authorized maximum.",
    "hint": "The job would exceed --max-credits. Re-estimate, then raise the cap only with the user's approval.",
    "next": "spyglass estimate <input> --objects <list>"
  }
}
```

Example values, a job still running after the 90-minute wait (exit 5):

```json
{
  "error": {
    "code": "still_running",
    "message": "Still running. Check later: spyglass status job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c",
    "hint": "The job is still running; do not start a duplicate.",
    "next": "spyglass download job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c"
  },
  "job": "job_4f1c9a2b7d3e4f5a8b9c0d1e2f3a4b5c"
}
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success. |
| `1` | The job or the request failed. With `annotate`, some inputs failed; see `report.json`. |
| `2` | Bad usage: a missing option, an invalid value, a request the API rejects as invalid, or a folder that is not empty. |
| `3` | Not signed in, or the login expired. |
| `4` | Over budget, or not enough credits. |
| `5` | The job is still running. Check it later with `status`. |

## Examples

```bash
spyglass estimate ./clips --objects "person" --frames 200 --json
spyglass annotate ./clips --objects "person" --frames 200 --max-credits 200 --format yolo
spyglass discover ./clips --frames 5 --max-credits 50
spyglass jobs
spyglass download job_4f1c9a --output ./dataset-copy
```

See [Authentication](/docs/authentication), [Dataset generation](/docs/dataset-generation) and [Limits and errors](/docs/limits-and-errors).
