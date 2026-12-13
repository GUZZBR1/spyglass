#!/bin/sh
# Vercel Ignored Build Step: exit 0 = skip the build, exit 1 = build.
#
# The site is the repo root (Next.js); api/, cli/, engine/ and benchmarks/
# ship through their own pipelines and must not spend Vercel deployments.
# Compare against the last successful deployment of this branch
# (VERCEL_GIT_PREVIOUS_SHA), not HEAD^: a push can carry several commits and
# Vercel only builds the last one. When in doubt, build.
set -u

base="${VERCEL_GIT_PREVIOUS_SHA:-}"
if [ -z "$base" ]; then
  echo "No previous deployment for this branch; building."
  exit 1
fi
if ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  # Shallow clone (depth 10): the previous deployment may be out of reach.
  echo "Previous deployment $base not in clone; building."
  exit 1
fi

# Everything the built site is made of. public/ includes docs/*.md and
# llms.txt, which the site serves and renders.
git diff --quiet "$base" HEAD -- \
  src public \
  package.json package-lock.json \
  next.config.ts tsconfig.json \
  vercel.json .vercelignore scripts/vercel-ignore-build.sh
status=$?

if [ "$status" -eq 0 ]; then
  echo "No site files changed since $base; skipping build."
  exit 0
fi
echo "Site files changed since $base (or diff failed: $status); building."
exit 1
