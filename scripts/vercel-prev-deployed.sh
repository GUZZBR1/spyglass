#!/bin/sh
# Print the head SHA of the last run of this workflow on $BRANCH whose
# deploy job actually succeeded, or nothing if there is none.
# A run whose triage skipped the deploy still concludes "success", so the
# run conclusion alone is not a deployment reference: an API-only branch
# would become its own reference, and later syncing main's site changes
# would publish a preview identical to main. Only a successful deploy job
# counts; with none, triage falls back to the merge-base first-preview test.
# Env: BRANCH, GITHUB_REPOSITORY, GITHUB_RUN_ID, GH_TOKEN.
set -u

RUNS="$(gh api -X GET \
  "repos/$GITHUB_REPOSITORY/actions/workflows/vercel.yml/runs" \
  -f branch="$BRANCH" -f status=success -f per_page=30 \
  --jq '.workflow_runs[] | "\(.id) \(.head_sha)"' 2>/dev/null)" || RUNS=""

echo "$RUNS" | while read -r run_id sha; do
  [ -n "$run_id" ] || continue
  [ "$run_id" = "${GITHUB_RUN_ID:-}" ] && continue
  deployed="$(gh api -X GET \
    "repos/$GITHUB_REPOSITORY/actions/runs/$run_id/jobs" \
    --jq '[.jobs[] | select(.name == "Deploy site to Vercel" and .conclusion == "success")] | length' \
    2>/dev/null)" || deployed=0
  if [ "${deployed:-0}" -gt 0 ] 2>/dev/null; then
    echo "$sha"
    break
  fi
done
