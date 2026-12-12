# Spyglass

Annotate images and videos by naming what to find. Private beta, by invitation, no payments yet.

| Folder | What it is | Runs on |
|---|---|---|
| `src/` | Landing page (Next.js) | Vercel |
| `api/` | Accounts, credits, jobs, invite links, `/admin` | Cloudflare Workers, D1, R2 |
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

The site deploys by itself: Vercel builds every commit on `main` as production, and other branches as previews.
The API (`wrangler deploy`) and the GPU service (`modal deploy`) are still deployed by hand.

What agents read is in `public/`: `llms.txt`, `skill.md` (same as `cli/SKILL.md`), `docs.md`, `index.md`,
`robots.txt` and `sitemap.xml`.

Each folder has its own README. The CLI package served by the site is `public/spyglass-cli.tgz`;
rebuild it after changing the CLI:

```bash
cd cli && npm run build && npm pack && mv spyglass-cli-*.tgz ../public/spyglass-cli.tgz
```
