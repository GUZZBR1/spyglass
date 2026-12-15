import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Guards for the public OpenAPI description and the RFC 9727 API catalog.
// The spec is hand-written against api/src/index.ts; these tests keep it
// complete (every operation identified and error-documented), honest
// (private beta, opaque bearer token, microdollar money), scoped to the
// client surface only, and in sync with the human API reference.

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");
const specText = read("public/openapi.json");
const spec = JSON.parse(specText);

const METHODS = ["get", "post", "put", "patch", "delete"];
const operations = Object.entries(spec.paths).flatMap(([route, item]) =>
  METHODS.filter((method) => item[method]).map((method) => ({
    route,
    method,
    operation: item[method],
  })),
);

// The whole public client surface. Anything else in the spec is a leak:
// invite/device bootstrap stays out (it is a CLI/human flow), and admin or
// runner-internal routes must never be documented.
const ALLOWLIST = new Set([
  "get /",
  "get /v1/me",
  "post /v1/auth/logout",
  "get /v1/balance",
  "post /v1/estimates",
  "post /v1/jobs",
  "get /v1/jobs",
  "get /v1/jobs/{id}",
  "delete /v1/jobs/{id}",
  "put /v1/jobs/{id}/files/{name}",
  "post /v1/jobs/{id}/files/{name}",
  "post /v1/jobs/{id}/start",
  "post /v1/jobs/{id}/cancel",
  "get /v1/jobs/{id}/result",
  "get /v1/jobs/{id}/result/{path}",
]);

test("the description is OpenAPI 3.1 for the real API, honestly scoped", () => {
  assert.match(spec.openapi, /^3\.1\./);
  assert.deepEqual(spec.servers, [{ url: "https://api.spyglass-ai.workers.dev" }]);
  assert.match(spec.info.description, /private beta/i);
  assert.match(spec.info.description, /invite only/i);
  assert.match(spec.info.description, /microdollars/i);
  assert.match(spec.info.description, /bootstrap endpoints are intentionally not part/i);
  const bearer = spec.components.securitySchemes.bearerAuth;
  assert.equal(bearer.type, "http");
  assert.equal(bearer.scheme, "bearer");
  // The token is opaque, not a JWT; claiming a format would mislead clients.
  assert.ok(!("bearerFormat" in bearer));
  assert.deepEqual(spec.security, [{ bearerAuth: [] }]);
  assert.deepEqual(spec.paths["/"].get.security, []);
});

test("paths are exactly the client allowlist, with nothing sensitive named", () => {
  assert.deepEqual(
    new Set(operations.map(({ method, route }) => `${method} ${route}`)),
    ALLOWLIST,
  );
  for (const forbidden of ["/admin", "/internal", "/v1/auth/invite", "/v1/auth/device", "/v1/auth/token"]) {
    assert.ok(!specText.includes(forbidden), `spec must not mention ${forbidden}`);
  }
  const codes = spec.components.schemas.Error.properties.error.properties.code.enum;
  for (const forbidden of ["bad_invite", "not_running", "bad_progress", "invite_revoked"]) {
    assert.ok(!codes.includes(forbidden), `error enum must not include ${forbidden}`);
  }
});

test("every operation is identified, summarized and documents a 4xx", () => {
  const ids = new Set();
  for (const { method, route, operation } of operations) {
    assert.ok(operation.operationId, `${method} ${route} needs an operationId`);
    assert.ok(!ids.has(operation.operationId), `duplicate operationId ${operation.operationId}`);
    ids.add(operation.operationId);
    assert.ok(operation.summary?.length > 0, `${method} ${route} needs a summary`);
    assert.ok(
      Object.keys(operation.responses).some((status) => /^4\d\d$/.test(status)),
      `${method} ${route} needs a documented 4xx response`,
    );
  }
});

test("job creation requires the idempotency key and the cost ceiling", () => {
  const create = spec.paths["/v1/jobs"].post;
  assert.ok(
    create.parameters.some((parameter) => parameter.$ref === "#/components/parameters/IdempotencyKey"),
  );
  const key = spec.components.parameters.IdempotencyKey;
  assert.equal(key.name, "Idempotency-Key");
  assert.equal(key.in, "header");
  assert.equal(key.required, true);
  const ceiling = spec.components.schemas.JobCreateRequest.allOf[1];
  assert.deepEqual(ceiling.required, ["max_cost_micro"]);
  assert.equal(ceiling.properties.max_cost_micro.type, "integer");
});

test("every local $ref resolves", () => {
  const refs = [];
  const walk = (value) => {
    if (Array.isArray(value)) value.forEach(walk);
    else if (value && typeof value === "object") {
      for (const [name, child] of Object.entries(value)) {
        if (name === "$ref") refs.push(child);
        else walk(child);
      }
    }
  };
  walk(spec);
  assert.ok(refs.length > 0);
  for (const ref of refs) {
    assert.ok(ref.startsWith("#/"), `unexpected external ref ${ref}`);
    const target = ref
      .slice(2)
      .split("/")
      .reduce((node, part) => node?.[part.replaceAll("~1", "/").replaceAll("~0", "~")], spec);
    assert.ok(target, `unresolvable ref ${ref}`);
  }
});

test("the spec and the human API reference describe the same operations", () => {
  // Anti-drift: parse `METHOD /path` mentions out of the reference, drop the
  // bootstrap endpoints the public spec deliberately omits, and require an
  // exact match in both directions.
  const bootstrap = new Set([
    "post /v1/auth/invite",
    "post /v1/auth/device",
    "post /v1/auth/token",
  ]);
  const documented = new Set();
  for (const match of read("public/docs/api-reference.md").matchAll(
    /`(GET|POST|PUT|PATCH|DELETE) (\/[^`\s?]*)/g,
  )) {
    const route = match[2].replace(/:([a-z]+)/g, "{$1}");
    const entry = `${match[1].toLowerCase()} ${route}`;
    if (!bootstrap.has(entry)) documented.add(entry);
  }
  assert.deepEqual(documented, ALLOWLIST);
});

test("the API catalog is a valid RFC 9727 linkset without a status link", () => {
  const catalog = JSON.parse(read("public/.well-known/api-catalog"));
  assert.deepEqual(Object.keys(catalog), ["linkset"]);
  assert.equal(catalog.linkset.length, 1);
  const [entry] = catalog.linkset;
  assert.equal(entry.anchor, "https://api.spyglass-ai.workers.dev/v1");
  assert.deepEqual(entry["service-desc"], [
    { href: "https://spyglass-roan.vercel.app/openapi.json", type: "application/json" },
  ]);
  assert.deepEqual(entry["service-doc"], [
    { href: "https://spyglass-roan.vercel.app/docs/api-reference", type: "text/html" },
  ]);
  // There is no public status endpoint; inventing one would point at a 401.
  assert.ok(!("status" in entry));
});

test("headers serve the catalog and spec with discovery links", () => {
  const config = read("next.config.ts");
  assert.match(config, /application\/linkset\+json; profile=\\?"https:\/\/www\.rfc-editor\.org\/info\/rfc9727\\?"/);
  assert.match(config, /rel="api-catalog"/);
  assert.match(config, /rel="service-desc"/);
  assert.match(config, /"\/openapi\.json"/);
  assert.match(config, /"\/\.well-known\/api-catalog"/);
});
