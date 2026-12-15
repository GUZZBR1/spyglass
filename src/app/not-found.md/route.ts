import { markdown404Response } from "@/lib/markdown-404.mjs";

// Destination of the fallback rewrite in next.config.ts: a path that matches
// no file and no route, asked for as Markdown, lands here and gets a real
// 404 with a Markdown body. Every method answers the same, so a POST to an
// unknown path is a 404 too, not a 405. Visiting /not-found.md directly is
// also just this 404.
export function GET() {
  return markdown404Response();
}

export const POST = GET;
export const PUT = GET;
export const PATCH = GET;
export const DELETE = GET;
export const OPTIONS = GET;
