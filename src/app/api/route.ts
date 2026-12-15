import { apiNotFoundResponse } from "@/lib/api-not-found.mjs";

// The exact /api path answers the same structured 404 as /api/* (the
// catch-all next door never sees the bare path).
export function GET() {
  return apiNotFoundResponse();
}

export const POST = GET;
export const PUT = GET;
export const PATCH = GET;
export const DELETE = GET;
export const OPTIONS = GET;
