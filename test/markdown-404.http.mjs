import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import path from "node:path";
import test from "node:test";
import next from "next";

// HTTP proof for the Markdown 404, the /api JSON 404, the /privacy
// redirect and the privacy page against the production build (run
// `npm run build` first). This is not part of the `npm test` glob and is
// not wired into CI yet: the GitHub App lacks workflows permission, so the
// one-line ci.yml step next to ard-discovery.http.mjs needs the maintainer.
// The unit suite (test/markdown-404.test.mjs, in CI via `npm test`) guards
// the same contracts without a build.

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
    for (const link of ["](/llms.txt)", "](/skill.md)", "](/docs/authentication.md)", "](/docs)", "](/)"]) {
      assert.ok(body.includes(link), `${pathname} body is missing ${link}`);
    }
  }

  // Unknown path, browser: the HTML 404 is unchanged.
  const html404 = await get("/nao-existe", "text/html");
  assert.equal(html404.status, 404);
  assert.equal(html404.headers.get("content-type")?.split(";")[0], "text/html");
  const html404Body = await html404.text();
  assert.ok(html404Body.includes("This page could not be found."));

  // q=0 is a refusal: the same unknown paths answer the browser HTML,
  // byte-identical to the text/html response, never Markdown.
  for (const pathname of ["/nao-existe", "/docs/inexistente"]) {
    // Warm the HTML response first: the first HTML hit on an unknown docs
    // slug streams the prerendered shell with 200 before notFound() lands
    // (pre-existing PPR behaviour, same for a browser); from the second
    // hit the cached 404 answers. q=0 must match the browser either way.
    await (await get(pathname, "text/html")).body.cancel();
    const refused = await get(pathname, "text/markdown;q=0");
    assert.equal(refused.headers.get("content-type")?.split(";")[0], "text/html", pathname);
    const browser = await get(pathname, "text/html");
    assert.equal(refused.status, browser.status, pathname);
    assert.equal(await refused.text(), await browser.text(), `${pathname} q=0 body differs from HTML`);
  }
  const refusedRoot = await get("/nao-existe", "text/html, text/markdown;q=0, */*;q=0.8");
  assert.equal(refusedRoot.status, 404);
  assert.equal(await refusedRoot.text(), html404Body);

  // Media types are case-insensitive: TEXT/MARKDOWN is still Markdown.
  for (const pathname of ["/nao-existe", "/docs/inexistente"]) {
    const response = await get(pathname, "TEXT/MARKDOWN");
    assert.equal(response.status, 404, pathname);
    assert.equal(response.headers.get("content-type")?.split(";")[0], "text/markdown", pathname);
    assert.ok(response.headers.get("vary")?.split(",").map((v) => v.trim()).includes("Accept"), pathname);
    assert.equal(response.headers.get("cache-control"), "no-store", pathname);
    await response.body.cancel();
  }

  // The Markdown 404 itself varies on Accept and is never stored.
  const markdown404 = await get("/nao-existe", "text/markdown");
  assert.ok(markdown404.headers.get("vary")?.split(",").map((v) => v.trim()).includes("Accept"));
  assert.equal(markdown404.headers.get("cache-control"), "no-store");
  await markdown404.body.cancel();

  // Known pages honour the same negotiation: q=0 gets HTML, any case of
  // text/markdown gets the Markdown version.
  for (const pathname of ["/", "/docs/quickstart"]) {
    const refused = await get(pathname, "text/markdown;q=0");
    assert.equal(refused.status, 200, pathname);
    assert.equal(refused.headers.get("content-type")?.split(";")[0], "text/html", pathname);
    await refused.body.cancel();
    const upper = await get(pathname, "TEXT/MARKDOWN");
    assert.equal(upper.status, 200, pathname);
    assert.equal(upper.headers.get("content-type")?.split(";")[0], "text/markdown", pathname);
    assert.ok(upper.headers.get("vary")?.split(",").map((v) => v.trim()).includes("Accept"), pathname);
    await upper.body.cancel();
  }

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

  // /privacy is the usual guess: it redirects to the real page.
  const privacyRedirect = await get("/privacy", "text/html");
  assert.equal(privacyRedirect.status, 307);
  assert.ok(privacyRedirect.headers.get("location")?.endsWith("/docs/privacy"));
  await privacyRedirect.body.cancel();

  // No API on this domain: /api and /api/* answer a structured JSON 404
  // pointing at the real API, whatever the Accept header or method.
  for (const pathname of ["/api", "/api/jobs", "/api/v1/jobs"]) {
    for (const accept of ["application/json", "text/markdown", "text/html"]) {
      const response = await get(pathname, accept);
      assert.equal(response.status, 404, `${pathname} ${accept}`);
      assert.equal(response.headers.get("content-type")?.split(";")[0], "application/json", pathname);
      assert.equal(response.headers.get("cache-control"), "no-store", pathname);
      const body = await response.json();
      assert.equal(body.error.code, "not_found", pathname);
      assert.ok(
        body.error.message.includes("https://api.spyglass-ai.workers.dev"),
        `${pathname} message must carry the absolute API URL`,
      );
    }
  }
  const posted = await fetch(new URL("/api/jobs", origin), {
    method: "POST",
    headers: { Accept: "application/json" },
    redirect: "manual",
    signal: AbortSignal.timeout(5_000),
  });
  assert.equal(posted.status, 404);
  assert.equal((await posted.json()).error.code, "not_found");

  // /auth.md is delivered by a sibling change: either it exists (200) or it
  // is still an unknown path and answers the Markdown 404 — never HTML.
  const auth = await get("/auth.md", "text/markdown");
  assert.ok([200, 404].includes(auth.status), `/auth.md answered ${auth.status}`);
  if (auth.status === 404) {
    assert.equal(auth.headers.get("content-type")?.split(";")[0], "text/markdown");
  }
  await auth.body.cancel();
});
