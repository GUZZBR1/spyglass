import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import path from "node:path";
import test from "node:test";
import next from "next";

// HTTP proof for the Markdown 404 and the privacy page against the
// production build (run `npm run build` first). Like ard-discovery.http.mjs
// this is not part of the `npm test` glob; CI runs it explicitly after build.

const hostname = "127.0.0.1";
const dir = path.join(import.meta.dirname, "..");

test("unknown paths answer Markdown 404 only when Markdown is asked for", { timeout: 30_000 }, async (t) => {
  const app = next({ dev: false, dir, hostname });
  t.after(() => app.close());
  await app.prepare();
  const server = createServer(app.getRequestHandler());
  server.listen(0, hostname);
  await once(server, "listening");
  t.after(() => {
    server.close();
    server.closeAllConnections();
  });
  const origin = `http://${hostname}:${server.address().port}`;
  const get = (pathname, accept) =>
    fetch(new URL(pathname, origin), {
      headers: { Accept: accept },
      redirect: "manual",
      signal: AbortSignal.timeout(5_000),
    });

  // Unknown path, Markdown asked: a real 404 with a Markdown body and links.
  for (const pathname of ["/nao-existe", "/docs/inexistente", "/docs/inexistente.md", "/pricing"]) {
    const response = await get(pathname, "text/markdown");
    assert.equal(response.status, 404, pathname);
    assert.equal(response.headers.get("content-type")?.split(";")[0], "text/markdown", pathname);
    const body = await response.text();
    for (const link of ["](/llms.txt)", "](/skill.md)", "](/auth.md)", "](/docs)", "](/)"]) {
      assert.ok(body.includes(link), `${pathname} body is missing ${link}`);
    }
  }

  // Unknown path, browser: the HTML 404 is unchanged.
  const html404 = await get("/nao-existe", "text/html");
  assert.equal(html404.status, 404);
  assert.equal(html404.headers.get("content-type")?.split(";")[0], "text/html");
  assert.ok((await html404.text()).includes("This page could not be found."));

  // Existing pages keep serving Markdown with 200.
  for (const pathname of ["/", "/docs", "/docs/quickstart", "/docs/quickstart.md", "/docs/privacy", "/docs/privacy.md", "/skill.md", "/llms.txt"]) {
    const response = await get(pathname, "text/markdown");
    assert.equal(response.status, 200, pathname);
    await response.body.cancel();
  }
  const privacy = await get("/docs/privacy", "text/markdown");
  assert.ok((await privacy.text()).includes("# Privacy"));

  // Existing non-page files are not hijacked by a Markdown Accept header.
  for (const pathname of ["/.well-known/ard.json", "/install", "/robots.txt", "/sitemap.xml"]) {
    const response = await get(pathname, "text/markdown");
    assert.equal(response.status, 200, pathname);
    await response.body.cancel();
  }

  // Old docs slugs still redirect, even for Markdown requests.
  const moved = await get("/docs/commands", "text/markdown");
  assert.equal(moved.status, 308);
  assert.ok(moved.headers.get("location")?.endsWith("/docs/cli-reference"));
  await moved.body.cancel();

  // /auth.md is delivered by a sibling change: either it exists (200) or it
  // is still an unknown path and answers the Markdown 404 — never HTML.
  const auth = await get("/auth.md", "text/markdown");
  assert.ok([200, 404].includes(auth.status), `/auth.md answered ${auth.status}`);
  if (auth.status === 404) {
    assert.equal(auth.headers.get("content-type")?.split(";")[0], "text/markdown");
  }
  await auth.body.cancel();
});
