// The Markdown 404: what an agent gets when it asks for Markdown at a path
// that does not exist. Plain .mjs so the proxy, the /not-found.md route
// handler and the Node test suite can all import the same logic without a
// build step.
//
// Two mechanisms share this module, because neither covers the whole site:
// - next.config.ts fallback rewrite sends any unmatched path with
//   `Accept: text/markdown` to /not-found.md. Fallback rewrites run after
//   public files and dynamic routes, so existing pages, .md files,
//   well-known catalogs, installers and assets are never hijacked.
// - src/proxy.ts covers /docs/<slug>, where the dynamic docs route matches
//   every slug and renders the HTML not-found page before a fallback
//   rewrite could run. The proxy only runs for Markdown requests under
//   /docs/, and only answers when the slug is not a real page.

/** Docs slugs, mirroring src/lib/docs.ts. test/markdown-404.test.mjs guards the mirror. */
export const DOC_SLUGS = [
  "quickstart",
  "installation",
  "concepts",
  "authentication",
  "pricing",
  "object-extraction",
  "image-segmentation",
  "automatic-labeling",
  "object-discovery",
  "dataset-generation",
  "batch-processing",
  "export-formats",
  "use-cases/computer-vision-datasets",
  "use-cases/ai-agents",
  "use-cases/data-annotation",
  "use-cases/ml-pipelines",
  "cli-reference",
  "api-reference",
  "integration-guides",
  "configuration",
  "limits-and-errors",
  "benchmarks",
  "methodology",
  "known-limitations",
  "agents",
  "faq",
  "troubleshooting",
  "privacy",
];

/** Old docs slugs that redirect to a current page (next.config.ts redirects). */
export const REDIRECTED_DOC_SLUGS = ["commands", "http-api", "limits", "output"];

/**
 * Same negotiation rule as the markdown rewrites in next.config.ts: the
 * Accept header mentions text/markdown. (Like those rewrites, this does not
 * parse q-values; `text/markdown;q=0` still counts as asking for Markdown.)
 * @param {string | null | undefined} accept
 */
export function wantsMarkdown(accept) {
  return typeof accept === "string" && accept.includes("text/markdown");
}

/**
 * Whether a pathname under /docs/ is a real page: a current slug, an old
 * slug that redirects, either with a .md suffix, or the docs index itself.
 * Case-sensitive on purpose: /docs/QUICKSTART is not a page, matching the
 * HTML route, which 404s it too.
 * @param {string} pathname
 */
export function isKnownDocsPath(pathname) {
  let path = pathname;
  try {
    path = decodeURIComponent(path);
  } catch {
    // A malformed escape is not a page either; fall through with the raw path.
  }
  if (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
  if (path === "/docs") return true;
  if (!path.startsWith("/docs/")) return false;
  const slug = path.slice("/docs/".length).replace(/\.md$/, "");
  return DOC_SLUGS.includes(slug) || REDIRECTED_DOC_SLUGS.includes(slug);
}

export const MARKDOWN_404_BODY = `# 404: page not found

This page does not exist. If you are an agent, start from one of these:

- [llms.txt](/llms.txt): index of the documentation
- [skill.md](/skill.md): how an agent sets up and uses spyglass
- [auth.md](/auth.md): authentication for agents
- [Documentation](/docs): the docs index
- [Home](/): what spyglass is and how to get access
`;

export function markdown404Response() {
  return new Response(MARKDOWN_404_BODY, {
    status: 404,
    headers: {
      "content-type": "text/markdown; charset=utf-8",
      // The same URL serves HTML without the Markdown Accept header, and a
      // page created later must not be masked by a cached 404.
      vary: "Accept",
      "cache-control": "no-store",
    },
  });
}
