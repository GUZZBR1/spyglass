#!/usr/bin/env python3
"""Print the last successfully deployed SHA per service, or 'unknown'.

Usage: deploy-prev.py <api-environment> <engine-environment>
Env: GH_TOKEN, GITHUB_REPOSITORY.
References come from GitHub Deployment records each deploy job writes with
the exact target SHA it published — never the workflow event SHA, which
differs from the published tree whenever main moved before checkout or an
old run is re-run. A deployment whose latest status is failure, error or
in_progress newer than the last success makes the state unknown: the
engine publishes two Modal apps in separate steps, so a partial publish
must not be diffed away by a later revert.
"""
import json, os, sys, urllib.request

def get(path):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)

def decide(deployments):
    """deployments: newest first, each {sha, state} (latest status)."""
    for deployment in deployments:
        if deployment["state"] == "success":
            return deployment["sha"]
        if deployment["state"] in ("failure", "error", "in_progress", "queued", "pending"):
            return "unknown"
    return "unknown"

def main():
    out = []
    for environment in sys.argv[1:]:
        try:
            deployments = []
            for dep in get(f"/deployments?environment={environment}&per_page=30"):
                statuses = get(f"/deployments/{dep['id']}/statuses?per_page=1")
                deployments.append({"sha": dep["sha"],
                                    "state": statuses[0]["state"] if statuses else "pending"})
            out.append(decide(deployments))
        except Exception as error:  # unknown deploys, never guesses
            print(f"reference lookup failed for {environment}: {error}", file=sys.stderr)
            out.append("unknown")
    print(" ".join(out))

if __name__ == "__main__":
    main()
