// There is no API on the landing domain. An agent probing /api/* here gets a
// structured 404 pointing at the real API instead of an HTML page.
const body = {
  error: {
    code: "not_found",
    message: "No API on this domain. The spyglass API is at https://api.spyglass-ai.workers.dev; see /openapi.json and /auth.md.",
  },
};

export function GET() {
  return Response.json(body, { status: 404, headers: { "Cache-Control": "no-store" } });
}

export const POST = GET;
export const PUT = GET;
export const PATCH = GET;
export const DELETE = GET;
