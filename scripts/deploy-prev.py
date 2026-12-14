#!/usr/bin/env python3
"""Print the last successfully deployed SHA per service, or 'unknown'.

Usage: deploy-prev.py <api-job-name> <engine-job-name>
Env: GH_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID (excluded).
A run whose deploy job was skipped still concludes success, so the job
conclusion is the reference, not the run conclusion. A failed or cancelled
deploy job newer than the last success makes the state unknown: the engine
publishes two Modal apps in separate steps, so a failure after the first
step leaves production partially updated, and diffing a later revert
against the last success would skip restoring it.
"""
import json, os, sys, urllib.request

def get(path):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)

def decide(names, runs):
    """runs: newest first, each {head_sha, jobs: {name: conclusion}}."""
    wanted = {name: "unknown" for name in names}
    settled = set()
    for run in runs:
        for name in names:
            if name in settled:
                continue
            conclusion = run["jobs"].get(name)
            if conclusion == "success":
                wanted[name] = run["head_sha"]
                settled.add(name)
            elif conclusion in ("failure", "cancelled", "timed_out"):
                # Attempted after the last success: production may be
                # partially updated, so the reference is unknown.
                settled.add(name)
    return [wanted[name] for name in names]

def main():
    names = sys.argv[1:]
    try:
        runs = []
        for run in get("/actions/workflows/deploy.yml/runs?branch=main&status=completed&per_page=30")["workflow_runs"]:
            if str(run["id"]) == os.environ.get("GITHUB_RUN_ID"):
                continue
            jobs = {job["name"]: job["conclusion"]
                    for job in get(f"/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]}
            runs.append({"head_sha": run["head_sha"], "jobs": jobs})
        print(" ".join(decide(names, runs)))
    except Exception as error:  # unknown deploys, never guesses
        print(f"reference lookup failed: {error}", file=sys.stderr)
        print(" ".join("unknown" for _ in names))

if __name__ == "__main__":
    main()
