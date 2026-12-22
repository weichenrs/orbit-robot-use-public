"""Fetch ORBIT refs and export a local GitHub snapshot. See docs/SYNC.md."""
import argparse
import os
import re
import json
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def run(*args, env=None):
    return subprocess.check_output(args, encoding="utf-8", env=env).strip()


def pages(repo, endpoint):
    sep = "&" if "?" in endpoint else "?"
    path = f"repos/{repo}/{endpoint}{sep}per_page=100"
    rows = []
    url = "https://api.github.com/" + path
    while url:
        with urllib.request.urlopen(url, timeout=45) as response:
            rows.extend(json.load(response))
            link = response.headers.get("Link", "")
        match = re.search(r'<(https://api\.github\.com/[^>]+)>; rel="next"', link)
        url = match[1] if match else None
    return rows


def sync(code):
    if not (code / ".git").exists():
        sys.exit("Pass the checkout root, not a subdirectory.")

    def git(*args):
        return run("git", "-C", str(code), *args)

    origin = git("remote", "get-url", "origin").lower().removesuffix(".git")
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
        r"(weichenrs/orbit-robot-use-public)", origin)
    if not match:
        sys.exit("Unexpected origin. Check the checkout and repository owner.")
    repo = match[1]
    remote = f"https://github.com/{repo}.git"
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull)
    run("git", "-C", str(code), "-c", "credential.helper=", "-c", "http.extraHeader=",
        "fetch", "--refmap=", "--no-prune", "--tags", remote, "+refs/heads/*:refs/remotes/origin/*",
        "+refs/pull/*/head:refs/orbit/pr/*", env=env)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    dest = code.parent / (code.name + "-github") / stamp
    stage = dest.with_suffix(".partial")
    stage.mkdir(parents=True, mode=0o700)

    def save(name, data):
        (stage / (name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get(path):
        return pages(repo, path)

    branches = {b["name"]: b["commit"]["sha"] for b in get("branches")}
    for branch, sha in branches.items():
        if git("rev-parse", "--verify", "refs/remotes/origin/" + branch) != sha:
            sys.exit("Branch changed during fetch. Retry sync.")
    save("branches", branches)
    issues = [i for i in get("issues?state=all") if "pull_request" not in i]
    prs = get("pulls?state=all")
    save("issues", issues)
    save("pulls", prs)
    for name, path in [("comments", "issues/comments"), ("review-comments", "pulls/comments"),
                       ("labels", "labels"), ("milestones", "milestones?state=all")]:
        save(name, get(path))
    index = [f"# {repo} · {stamp} UTC", ""]
    for item in sorted(issues + prs, key=lambda i: i["number"], reverse=True):
        n = item["number"]
        kind = "Issue"
        if "head" in item:
            kind = "PR"
            save(f"reviews-{n}", get(f"pulls/{n}/reviews"))
            if git("rev-parse", "--verify", f"refs/orbit/pr/{n}") != item["head"]["sha"]:
                sys.exit(f"PR {n} changed. Retry sync.")
        title = re.sub(r"([^\w\s])", r"\\\1", item["title"])
        index.append(f"- {kind} [{n}](https://github.com/{repo}/issues/{n}) {item['state']} {title}")
    (stage / "INDEX.md").write_text("\n".join(index), encoding="utf-8")
    stage.rename(dest)
    print(f"{len(branches)} branches, {len(issues)} issues, {len(prs)} PRs. Snapshot: {dest}")
    print(git("status", "-sb"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, default=Path(__file__).resolve().parent)
    try:
        sync(parser.parse_args().checkout.resolve())
    except (OSError, subprocess.CalledProcessError, ValueError) as err:
        sys.exit(f"Sync incomplete: {err}")
