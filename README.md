# spyglass

Annotate images and videos by naming what to find. Private beta, by invitation, no payments yet.

| Folder | What it is | Runs on |
|---|---|---|
| `src/` | Landing page (Next.js) | Vercel |
| `api/` | Accounts, balance, jobs, invite links, `/admin` | Cloudflare Workers, D1, R2 |
| `engine/` | Frame selection, SAM 3, dataset export | Modal (GPU) |
| `cli/` | The `spyglass` command and the agent skill | The user's machine |

```bash
npm install && npm run dev     # landing page on http://localhost:3000; see .env.example
npm run lint && npm run build
```

Local verification is split by component: `npm run test:api` starts a local Wrangler/D1 integration fixture,
`npm run test:cli` builds and tests the CLI, and `npm run test:engine` runs the CPU-only Python tests (requires
its development dependencies and ffmpeg). `npm run typecheck:api` and `npm run typecheck:cli` check the two
TypeScript packages. CI runs these checks independently alongside the landing-page lint and production build.

The site deploys from GitHub Actions (`.github/workflows/vercel.yml`), not Vercel's Git
integration, so pushes that don't change site files never spend deployment quota: `main`
deploys as production, any other branch as a preview, and only when site files changed
since that branch's last successful deployment. It needs three repository secrets:
`VERCEL_TOKEN`, `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID`.
The API and the GPU service deploy automatically from GitHub Actions on every push to
`main` that touches `api/` or `engine/` (`.github/workflows/deploy.yml`). It needs four
repository secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `MODAL_TOKEN_ID` and
`MODAL_TOKEN_SECRET`.

What agents read is in `public/`: `llms.txt`, `skill.md` (same as `cli/SKILL.md`), `docs.md`, `index.md`,
`robots.txt` and `sitemap.xml`.

`api/`, `engine/`, `cli/` and `benchmarks/` each have their own README. The CLI is published to npm as `@spyglass-ai/cli`
(`npm install -g @spyglass-ai/cli`). To release: bump the version in `cli/package.json`
(the CLI reads it at startup, and a CLI test asserts `--version` matches), merge, then tag
`cli-v<version>` and push the tag; the publish workflow tests and publishes
with provenance via trusted publishing.

Licensing is per component — the CLI is Apache-2.0, the engine and API are
proprietary. See `LICENSING.md`.
