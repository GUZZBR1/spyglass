#!/usr/bin/env python3
"""Record a deployment attempt with the exact SHA being published.

Usage: deploy-record.py create <environment> <sha>   (prints deployment id)
       deploy-record.py status <deployment-id> <state>
Env: GH_TOKEN, GITHUB_REPOSITORY.
"""
import json, os, sys, urllib.request

def call(method, path, body):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        data=json.dumps(body).encode(), method=method,
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)

if sys.argv[1] == "create":
    dep = call("POST", "/deployments", {
        "ref": sys.argv[3], "environment": sys.argv[2], "auto_merge": False,
        "required_contexts": [], "transient_environment": False,
        "production_environment": True})
    call("POST", f"/deployments/{dep['id']}/statuses", {"state": "in_progress"})
    print(dep["id"])
else:
    call("POST", f"/deployments/{sys.argv[2]}/statuses", {"state": sys.argv[3]})
