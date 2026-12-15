import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import path from "node:path";
import test from "node:test";
import next from "next";

const hostname = "127.0.0.1";
const dir = path.join(import.meta.dirname, "..");

test("the production build serves the advertised catalogs and skill", { timeout: 30_000 }, async (t) => {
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
  const get = async (pathname, accept) => {
    const response = await fetch(new URL(pathname, origin), {
      headers: { Accept: accept },
      redirect: "error",
      signal: AbortSignal.timeout(5_000),
    });
    assert.equal(response.status, 200, pathname);
    assert.equal(response.headers.get("content-type")?.split(";")[0], accept, pathname);
    return response;
  };

  for (const [pathname, accept] of [
    ["/", "text/html"], ["/", "text/markdown"],
    ["/docs", "text/html"], ["/docs/quickstart", "text/markdown"],
  ]) {
    const response = await get(pathname, accept);
    const link = response.headers.get("link")?.match(/<([^>]+)>;\s*rel="ard"/)?.[1];
    await response.body.cancel();
    assert.equal(new URL(link, origin).href, `${origin}/.well-known/ard.json`, pathname);
  }

  const manifest = await (await get("/.well-known/ard.json", "application/ard+json")).json();
  const catalog = await (await get("/.well-known/ai-catalog.json", "application/ai-catalog+json")).json();
  assert.equal(catalog.specVersion, "0.9");
  assert.deepEqual(catalog.entries, manifest.entries);

  const [entry] = manifest.entries;
  const skill = new URL(entry.url);
  const publisher = entry.identifier.split(":")[2];
  assert.equal(skill.origin, `https://${publisher}`);
  const robots = await (await get("/robots.txt", "text/plain")).text();
  assert.ok(robots.split(/\r?\n/).includes(
    `Agentmap: https://${publisher}/.well-known/ard.json`,
  ));
  const artifact = await get(skill.pathname, entry.type);
  const legacy = await get("/skill.md", "text/markdown");
  assert.deepEqual(await artifact.bytes(), await legacy.bytes());
});
