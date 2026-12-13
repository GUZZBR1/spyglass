#!/bin/sh
# Print the triage reference for this branch, one of:
#   <sha>    head SHA of the last run whose deploy job actually succeeded
#   none     confirmed: no run of this workflow on the branch ever deployed
#   unknown  could not determine (API failure, or page limit reached)
# A run whose triage skipped the deploy still concludes "success", so the
# run conclusion alone is not a deployment reference. And examining only
# the first page is not enough either: after enough API-only pushes, the
# run that published the active preview falls off page one, and treating
# that as "never deployed" makes triage compare a site revert against the
# merge-base with main instead of against the preview — the revert then
# looks like no change and the stale preview stays live. So paginate until
# a deployment is found or the runs are exhausted; if neither can be
# established, say "unknown" and let triage deploy to be safe.
# Env: BRANCH, GITHUB_REPOSITORY, GITHUB_RUN_ID, GH_TOKEN.
#      VERCEL_PREV_MAX_PAGES caps pagination (default 10 pages of 100).
set -u

MAX_PAGES="${VERCEL_PREV_MAX_PAGES:-10}"
page=1
while [ "$page" -le "$MAX_PAGES" ]; do
  # First line: total_count. Rest: "<run_id> <head_sha>" per successful run.
  if ! RUNS="$(gh api -X GET \
    "repos/$GITHUB_REPOSITORY/actions/workflows/vercel.yml/runs" \
    -f branch="$BRANCH" -f status=success -f per_page=100 -f page="$page" \
    --jq '.total_count, (.workflow_runs[] | "\(.id) \(.head_sha)")' 2>/dev/null)"; then
    echo unknown
    exit 0
  fi
  total="$(printf '%s\n' "$RUNS" | head -n 1)"
  case "$total" in
    ''|*[!0-9]*) echo unknown; exit 0 ;;
  esac
  seen=0
  rest="$(printf '%s\n' "$RUNS" | tail -n +2)"
  while read -r run_id sha; do
    [ -n "$run_id" ] || continue
    seen=$((seen + 1))
    [ "$run_id" = "${GITHUB_RUN_ID:-}" ] && continue
    if ! deployed="$(gh api -X GET \
      "repos/$GITHUB_REPOSITORY/actions/runs/$run_id/jobs" \
      --jq '[.jobs[] | select(.name == "Deploy site to Vercel" and .conclusion == "success")] | length' \
      2>/dev/null)"; then
      # A newer run we cannot inspect might be the active deployment.
      echo unknown
      exit 0
    fi
    if [ "${deployed:-0}" -gt 0 ] 2>/dev/null; then
      echo "$sha"
      exit 0
    fi
  done <<EOF
$rest
EOF
  # Exhausted when this page returned fewer than a full page, or the
  # running offset covers total_count.
  if [ "$seen" -lt 100 ] || [ $((page * 100)) -ge "$total" ]; then
    echo none
    exit 0
  fi
  page=$((page + 1))
done

# Page limit reached with runs still unexamined: a deployment may exist
# beyond it. Unknown, not none — triage deploys rather than risk stale.
echo unknown
