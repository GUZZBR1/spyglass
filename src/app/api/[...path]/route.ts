import { apiNotFoundResponse } from "@/lib/api-not-found.mjs";

// Structured JSON 404 for anything under /api/ on the landing domain;
// the bare /api path is answered by ../route.ts with the same body.
export function GET() {
  return apiNotFoundResponse();
}

export const POST = GET;
export const PUT = GET;
export const PATCH = GET;
export const DELETE = GET;
export const OPTIONS = GET;
