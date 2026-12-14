<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme-banner-dark.svg">
  <img src="assets/readme-banner-light.svg" width="100%" alt="spyglass. Let your agent see more.">
</picture>

<div align="center">

<p>
<strong>Computer vision infrastructure for AI agents.</strong><br>
Turn videos and images into labeled datasets with a single command.
</p>

<p><sub>Private Beta &nbsp;•&nbsp; CLI · Apache 2.0 &nbsp;•&nbsp; COCO · YOLO · YOLO-seg</sub></p>

<p>
<a href="https://spyglass-roan.vercel.app/">Website</a> ·
<a href="https://spyglass-roan.vercel.app/docs/quickstart">Documentation</a> ·
<a href="https://spyglass-roan.vercel.app/docs/benchmarks">Benchmarks</a> ·
<a href="https://spyglass-roan.vercel.app/#demo">Request Access</a>
</p>

<a href="https://www.npmjs.com/package/@spyglass-ai/cli"><img src="https://img.shields.io/npm/v/%40spyglass-ai%2Fcli?label=npm%20cli&color=5654c0&style=flat-square" alt="spyglass CLI version on npm"></a>

</div>

> Private beta, by invitation only, with no open sign-up. Each invitation comes with US$20 of processing balance,
> and there are no payments yet. [Request access](https://spyglass-roan.vercel.app/#demo).

## From video to dataset.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme-pipeline-dark.svg">
  <img src="assets/readme-pipeline-light.svg" width="100%" alt="Video or images go into spyglass and come out as a labeled dataset: images with bounding boxes and segmentation masks in COCO, YOLO or YOLO-seg.">
</picture>

## Quickstart

You need Node.js 20 or newer and an invite link.

```bash
npm install -g @spyglass-ai/cli
```

<details>
<summary>Other ways to install: macOS, Linux and Windows scripts</summary>
<br>

macOS or Linux:

```bash
curl -fsSL https://spyglass-roan.vercel.app/install | sh
```

Windows (PowerShell):

```powershell
irm https://spyglass-roan.vercel.app/install.ps1 | iex
```

Check the install with `spyglass --version`. More in [installation](https://spyglass-roan.vercel.app/docs/installation).

</details>

Then sign in, estimate and label:

```bash
spyglass join "<your invite link>"

spyglass estimate ./video.mp4 \
  --objects "hand,screwdriver" --frames 200

spyglass annotate ./video.mp4 \
  --objects "hand,screwdriver" \
  --frames 200 \
  --format yolo-seg \
  --max-cost 0.50 \
  --output ./dataset
```

- `estimate` uploads nothing and shows the most the job can cost. Approve that cap before you run `annotate`.
- `--max-cost` is required. It is a hard cap in US dollars, and you pay only for processed frames.
- The `--output` folder must be empty or not exist yet.

<sub><a href="https://spyglass-roan.vercel.app/docs/cli-reference">CLI reference</a> · <a href="https://spyglass-roan.vercel.app/docs/export-formats">Export formats</a></sub>

## What you can do

<table>
<tr>
<td width="50%" valign="top">
<img src="assets/readme-icon-discovery.svg" width="28" alt="">
<br><b>Object discovery</b><br>
Automatically discover objects in your videos and images.
</td>
<td width="50%" valign="top">
<img src="assets/readme-icon-labeling.svg" width="28" alt="">
<br><b>Auto-labeling</b><br>
Generate bounding boxes and segmentation masks.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="assets/readme-icon-agent.svg" width="28" alt="">
<br><b>Agent-ready CLI</b><br>
Let your AI agent run the labeling workflow.
</td>
<td width="50%" valign="top">
<img src="assets/readme-icon-export.svg" width="28" alt="">
<br><b>Dataset export</b><br>
Export datasets in COCO, YOLO and YOLO-seg.
</td>
</tr>
</table>

## Object discovery and agent integration

You do not have to name the objects. [Object discovery](https://spyglass-roan.vercel.app/docs/object-discovery) can list them first,
or find and label them in one job:

```bash
# name the objects first
spyglass discover ./video.mp4 --max-cost 0.25

# or discover and label in one job
spyglass annotate ./video.mp4 --objects auto --frames 200 --format yolo-seg \
  --max-cost 0.60 --output ./dataset-auto
```

Your own agent can run the whole workflow:

1. **Install and join.** It installs the CLI and signs in with your invite link.
2. **Approve a cap.** It estimates, shows you the maximum, and asks before it uploads or spends anything.
3. **Get the dataset.** `annotate` uploads the file, runs the job and downloads the dataset to your folder.

Point it at the [agent skill](https://spyglass-roan.vercel.app/skill.md) or the [agent docs](https://spyglass-roan.vercel.app/docs/agents).

> **Annotations are model output and no person reviews them.** Read `report.json` before you train.

## Pricing

| What | Price |
|---|---|
| Video, sampled at 1 frame per second | US$0.10 per minute |
| Images | US$2 per 1,000 |
| Discovery alone (`spyglass discover`) | US$0.25 per run |
| Discovery inside `--objects auto` | Included |

A job never costs more than its `--max-cost`. With `--objects auto`, US$0.25 is held until the annotation
completes and then refunded, so the cap must cover both. Included discovery samples up to 20 frames, within a
daily limit per account. Details in [pricing](https://spyglass-roan.vercel.app/docs/pricing).

## Benchmarks

Measured performance. Transparent methodology.

Labeling quality on COCO val2017, measured on 2026-12-14: 300 images, 2,144 prompted instances, matched at IoU ≥ 0.5.

| Precision | Recall | Mean IoU of matched instances |
|---|---|---|
| 66.0% | 73.7% | 0.83 |

The object names were given, so this measures labeling, not discovery. In a separate run on 25 images, discovery
named 41.5% of the ground-truth categories (exact-string match; synonyms count as misses). These are results for
one dataset and setup (NVIDIA L4, score threshold 0.5), not a promise about your data.

[Benchmark folder](benchmarks) · [Raw result](benchmarks/results/2026-12-14-concept-batch-gt-validation300.json) ·
[Method and limits](https://spyglass-roan.vercel.app/docs/benchmarks)

## Technical documentation

For working on spyglass itself. To use it, the [quickstart](#quickstart) is all you need.

<details>
<summary><b>Repository structure</b></summary>
<br>

| Path | What it holds |
|---|---|
| [`src/`](src) | The site (Next.js) |
| [`public/`](public) | Docs pages, installers, agent files |
| [`api/`](api/README.md) | Accounts, balance and jobs (Cloudflare) |
| [`engine/`](engine/README.md) | Inference and dataset export (Modal) |
| [`cli/`](cli/README.md) | The `spyglass` command and agent skill |
| [`benchmarks/`](benchmarks/README.md) | Measured performance |
| [`scripts/`](scripts) | Deploy triage |
| [`test/`](test) | Site and docs tests |
| [`.github/workflows/`](.github/workflows) | CI and deploy |

`/docs.md` and `/llms-full.txt` are generated by routes in [`src/app/`](src/app); they are not files in `public/`.

</details>

<details>
<summary><b>Local development</b></summary>
<br>

Development follows CI: Node.js 22, plus Python 3.12 and ffmpeg for the engine. Each block starts at the repo root.

Site, on <http://localhost:3000> (see [`.env.example`](.env.example)):

```bash
npm ci
npm run dev
```

API, on port 8787:

```bash
cd api && npm ci
printf 'ADMIN_SECRET=%s\nRUNNER_SECRET=%s\nRUNNER_URL=http://127.0.0.1:8788/\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" > .dev.vars
npm run dev -- --local --port 8787
```

The engine runs on CPU without GPU cost, but needs about 8 GB of free RAM and access to the SAM 3 model.
Follow [engine/README.md](engine/README.md).

</details>

<details>
<summary><b>Testing</b></summary>
<br>

A fresh clone needs dependencies installed in each component before the root shortcuts
(`npm run test:api`, `test:cli`, `test:engine`) work. These are the CI steps:

```bash
npm ci && npm run lint && npm test && npm run build
(cd api && npm ci && npm run typecheck && npm test)    # ports 8787 and 8788 must be free
(cd cli && npm ci && npm run typecheck && npm test)

# engine, inside a Python 3.12 virtual environment
python -m pip install -r engine/requirements-dev.txt --extra-index-url https://download.pytorch.org/whl/cpu
(cd engine && python -m ruff check spyglass_engine discover_app.py modal_service.py modal_app.py && python -m pytest -q tests)
```

</details>

<details>
<summary><b>Deployment</b></summary>
<br>

**Site** ([vercel.yml](.github/workflows/vercel.yml)). Runs on push to `main` and by manual dispatch
(`workflow_dispatch`). A preview of another branch is a manual dispatch on that branch. A push normally skips the
deploy when no site file changed since the last deployment; it deploys anyway when that reference is unknown or
unreachable, or the diff fails. A manual dispatch always deploys.
Secrets: `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.

**API and engine** ([deploy.yml](.github/workflows/deploy.yml)). Every push to `main` compares each service with its
last successful deployment ([rules](scripts/deploy-changes.sh)):

- The API redeploys when `api/`, `src/components/`, `src/app/tokens.css`, `src/app/icon.svg`,
  `src/app/favicon.ico`, the deploy workflow or `scripts/deploy-*` changed.
- The engine redeploys when `engine/`, the deploy workflow or `scripts/deploy-*` changed.
- A service with an unknown or unreachable reference is deployed. A manual dispatch on `main` deploys both.

Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`.

</details>

<details>
<summary><b>CLI releases</b></summary>
<br>

Bump the version in [cli/package.json](cli/package.json), update [cli/CHANGELOG.md](cli/CHANGELOG.md), merge, then
push the tag `cli-v<version>`. The tag must match the package version exactly, or
[publishing](.github/workflows/publish-cli.yml) stops.

</details>

## Licensing

Licensing is per component: the CLI is Apache 2.0, public docs are CC BY 4.0, and the engine and API are
proprietary. See [LICENSING.md](LICENSING.md).

<details>
<summary><b>Terms by component</b></summary>
<br>

| Component | Terms |
|---|---|
| CLI (`cli/`) | [Apache-2.0](cli/LICENSE) |
| Public docs and agent skill | CC BY 4.0 |
| Benchmark results and methodology | CC BY 4.0 |
| Engine, API, site, workflows and benchmark harness | Proprietary, all rights reserved |

Third-party models, including SAM 3, keep their own licenses.

</details>

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme-footer-dark.svg">
  <img src="assets/readme-footer-light.svg" width="100%" alt="">
</picture>

<div align="center">
<sub>spyglass · Let your agent see more.</sub>
</div>
