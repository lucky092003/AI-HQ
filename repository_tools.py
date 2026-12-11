"""Explicitly invoked repository operations; never merge or deploy."""
import json
import re
import shutil
import subprocess
from pathlib import Path

def command(args, cwd):
    result = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=120, shell=False)
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:])
    return result.stdout.strip()

def repository_status(path):
    root = Path(path).resolve(strict=True)
    git = shutil.which("git")
    if not git:
        raise RuntimeError("Git is not installed")
    actual = Path(command([git, "rev-parse", "--show-toplevel"], root)).resolve()
    if actual != root:
        raise ValueError("Select the repository root")
    return {"branch": command([git, "branch", "--show-current"], root),
            "head": command([git, "rev-parse", "HEAD"], root),
            "status": command([git, "status", "--porcelain"], root)}

def publish_draft(path, branch, title, body, expected_head, *, repository, base):
    """Call only after explicit approval of the exact commit and destination."""
    if not re.fullmatch(r"ai-hq/[a-zA-Z0-9_-]+", branch):
        raise ValueError("Only dedicated ai-hq branches are allowed")
    root = Path(path).resolve(strict=True)
    status = repository_status(root)
    if status["branch"] != branch or status["head"] != expected_head or status["status"]:
        raise ValueError("Branch, commit or working tree changed; review again")
    git, gh = shutil.which("git"), shutil.which("gh")
    if not gh:
        raise RuntimeError("Install and authenticate GitHub CLI")
    target = f"https://github.com/{repository}.git"
    if command([git, "remote", "get-url", "--push", "origin"], root) != target:
        raise ValueError("GitHub destination changed; review again")
    existing = json.loads(command([gh, "pr", "list", "--repo", repository, "--head", branch,
                                   "--state", "all", "--json", "url,isDraft,baseRefName,headRefOid,state"], root))
    if existing:
        pr = existing[0]
        if len(existing) == 1 and pr["state"] == "OPEN" and pr["isDraft"] and pr["baseRefName"] == base and pr["headRefOid"] == expected_head:
            return pr["url"]
        raise ValueError("A different PR already uses this branch")
    ref = "refs/heads/" + branch
    remote = command([git, "ls-remote", "--refs", target, ref], root)
    if remote and remote != f"{expected_head}\t{ref}":
        raise ValueError("Remote branch differs from the approved commit")
    if not remote:
        command([git, "-c", "core.hooksPath=.git/no-hooks", "push", f"--force-with-lease={ref}:",
                 target, f"{expected_head}:{ref}"], root)
    return command([gh, "pr", "create", "--repo", repository, "--draft", "--head", branch,
                    "--base", base, "--title=" + title, "--body=" + body], root)
