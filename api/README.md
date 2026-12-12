# Spyglass API

Cloudflare Worker with D1 (ledger, jobs) and R2 (temporary files).
Deployed at https://spyglass-api.reforma-ai-lucas-coimbra.workers.dev. Invites are made at `/admin` (password: `ADMIN_SECRET`).

## Local

```bash
npm install
printf 'ADMIN_SECRET=%s\nRUNNER_SECRET=%s\nRUNNER_URL=http://127.0.0.1:8788/\n' $(openssl rand -hex 24) $(openssl rand -hex 24) > .dev.vars
npx wrangler d1 execute spyglass --local --file schema.sql
npm run dev -- --port 8787
# in ../engine, with .dev.vars exported:  python -m spyglass_engine.runner
```

`npm test` needs `wrangler dev` running and port 8788 free (the test plays the runner).

Beta accounts: `POST /v1/admin/users {email}` returns an invite code; `POST /v1/admin/grants {email, credits, ref}`
adds credits. Both need `Authorization: Bearer $ADMIN_SECRET`. 1 credit = 1 image.

## Deploy from scratch

1. `wrangler d1 create spyglass`, put the id in `wrangler.toml`, run the schema with `--remote`.
2. `wrangler r2 bucket create spyglass-files`, with a lifecycle rule deleting objects after 2 days as a backstop.
3. `modal secret create spyglass-runner RUNNER_SECRET=...` and `modal deploy modal_service.py` (in `../engine`).
4. `wrangler secret put ADMIN_SECRET`, `RUNNER_SECRET`, `RUNNER_URL`; `wrangler deploy`.

## Not done yet

- Payments (Stripe): credits are only granted by the admin.
- Accounts are invite-link based; there is no self sign-up or email verification. A link stays valid until a new one is made.
- A job that fails is free for the user, although the GPU may already have run.
- Uploads and results pass through the Worker (50 MB parts, 2 GB per job). Presigned R2 URLs would take the load off the Worker.
- Rate limiting is a D1 counter; add Cloudflare's rate limiting rules before opening it up.
