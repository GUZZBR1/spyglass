#!/bin/sh
# Decide which services this run must deploy.
# Usage: deploy-changes.sh <prev-api-sha|unknown> <prev-engine-sha|unknown>
# Each reference is the head SHA of the last run whose deploy job for that
# service actually succeeded — never github.event.before: the concurrency
# queue holds one pending run, so a queued engine deploy can be replaced by
# an API-only push, and diffing only that push would silently strand the
# engine change in production. Unknown reference deploys, never guesses.
# Env: EVENT=workflow_dispatch deploys both.
set -u

decide() { # service prev paths-regex
  if [ "${EVENT:-}" = "workflow_dispatch" ]; then echo "$1=true (manual dispatch)"; return; fi
  if [ -z "$2" ] || [ "$2" = "unknown" ]; then echo "$1=true (no deployed reference)"; return; fi
  if [ "$2" = "$(git rev-parse HEAD)" ]; then echo "$1=false (already deployed)"; return; fi
  if ! git cat-file -e "$2^{commit}" 2>/dev/null; then echo "$1=true (reference unreachable)"; return; fi
  if git diff --name-only "$2" HEAD | grep -qE "$3"; then
    echo "$1=true (changed since $2)"
  else
    echo "$1=false (unchanged since $2)"
  fi
}

for line in \
  "$(decide api "${1:-unknown}" '^(api/|src/components/|src/app/(tokens\.css|icon\.svg|favicon\.ico)|\.github/workflows/deploy\.yml|scripts/deploy-)')" \
  "$(decide engine "${2:-unknown}" '^(engine/|\.github/workflows/deploy\.yml|scripts/deploy-)')"
do
  echo "$line"
  if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "${line%% *}" >> "$GITHUB_OUTPUT"; fi
done
