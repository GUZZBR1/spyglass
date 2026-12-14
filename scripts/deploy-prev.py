#!/usr/bin/env python3
"""Print the last successfully deployed SHA per service, or 'unknown'.

Usage: deploy-prev.py <api-job-name> <engine-job-name>
Env: GH_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID (excluded).
A run whose deploy job was skipped still concludes success, so the job
conclusion is the reference, not the run conclusion.
"""
import json, os, sys, urllib.request

def get(path):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)

def main():
    wanted = {name: "unknown" for name in sys.argv[1:]}
    try:
        runs = get("/actions/workflows/deploy.yml/runs?branch=main&status=completed&per_page=30")["workflow_runs"]
        for run in runs:
            if str(run["id"]) == os.environ.get("GITHUB_RUN_ID"):
                continue
            if all(v != "unknown" for v in wanted.values()):
                break
            for job in get(f"/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]:
                if job["name"] in wanted and wanted[job["name"]] == "unknown" and job["conclusion"] == "success":
                    wanted[job["name"]] = run["head_sha"]
    except Exception as error:  # unknown deploys both, never guesses
        print(f"reference lookup failed: {error}", file=sys.stderr)
    print(" ".join(wanted[name] for name in sys.argv[1:]))

if __name__ == "__main__":
    main()
