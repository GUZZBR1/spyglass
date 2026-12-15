import { NextResponse, type NextRequest } from "next/server";
import { isKnownDocsPath, markdown404Response, wantsMarkdown } from "@/lib/markdown-404.mjs";

// Markdown 404 for unknown docs slugs. The dynamic /docs/[...slug] route
// matches every slug, so the fallback rewrite in next.config.ts never sees
// these requests; without this proxy an agent asking for Markdown at
// /docs/<typo> gets the HTML not-found page. The matcher limits the proxy to
// Markdown requests under /docs/ — browsers and every other path are
// untouched, and known slugs (including .md forms and redirect sources)
// pass through to the existing rewrites and redirects.
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (!wantsMarkdown(request.headers.get("accept"))) return NextResponse.next();
  if (/^\/docs\//i.test(pathname) && !isKnownDocsPath(pathname)) return markdown404Response();
  return NextResponse.next();
}

export const config = {
  matcher: [
    {
      source: "/docs/:path*",
      // Literal copy of MARKDOWN_ACCEPT_PATTERN (src/lib/markdown-404.mjs):
      // matcher values must be statically analyzable constants. The test
      // suite guards that this copy and the pattern stay identical.
      has: [
        {
          type: "header",
          key: "accept",
          value:
            ".*?(?:^|,)\\s*[tT][eE][xX][tT]/[mM][aA][rR][kK][dD][oO][wW][nN](?:\\s*;(?!\\s*[Qq]\\s*=\\s*0+(?:\\.0+)?\\s*(?:;|,|$))[^,;]*)*\\s*(?:,|$).*",
        },
      ],
    },
  ],
};
