// There is no API on the landing domain. An agent probing /api or /api/*
// here gets a structured 404 pointing at the real API instead of an HTML
// page. Plain .mjs so both route handlers and the Node test suite share
// the exact response without a build step.

export const API_NOT_FOUND_BODY = {
  error: {
    code: "not_found",
    message:
      "No API on this domain. The spyglass API is at https://api.spyglass-ai.workers.dev; see /docs/api-reference and /docs/authentication.",
  },
};

export function apiNotFoundResponse() {
  return Response.json(API_NOT_FOUND_BODY, {
    status: 404,
    headers: { "cache-control": "no-store" },
  });
}
