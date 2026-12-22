#!/usr/bin/env python3
"""What is a pull request waiting for: you, or the maintainers?

    python3 pr_status.py owner/repo#45

Lists review comments and questions without an answer from the author, change
requests, failing checks, CLA and DCO checks, merge conflicts, how long it has
been quiet, and how many other pull requests the author has open there.

Exit codes: 0 nothing for you to do, 3 something waits for you, 2 the pull
request is closed or merged, 1 the check failed. Read-only, standard library
only, about 7 API requests. Uses GITHUB_TOKEN when set.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from github_api import GitHub, GitHubError, parse_ref  # noqa: E402

MAINTAINER = {"OWNER", "MEMBER", "COLLABORATOR"}
LEGAL = re.compile(r"\bCLA\b|licen[sc]e/cla|contributor licen[sc]e|\bDCO\b|sign[- ]?off|easycla", re.I)
BAD = {"failure", "timed_out", "cancelled", "startup_failure", "error"}


def ago(text, now):
    return max(0, (now - datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)).days)


def is_bot(user):
    return (user or {}).get("type") == "Bot" or ((user or {}).get("login") or "").endswith("[bot]")


def short(text, width=110):
    text = " ".join(re.sub(r"<!--.*?-->|```.*?```|^\s*>[^\n]*", " ", text or "", flags=re.S | re.M).split())
    if not text:
        return "(no text, open the link)"
    return text if len(text) <= width else text[:width - 3].rsplit(" ", 1)[0] + "..."


def open_threads(comments, author):
    """Review comment threads whose last message is not from the author."""
    threads = {}
    for c in comments:
        threads.setdefault(c.get("in_reply_to_id") or c["id"], []).append(c)
    waiting = []
    for items in threads.values():
        items.sort(key=lambda c: c["created_at"])
        last = items[-1]
        if (last.get("user") or {}).get("login") != author:
            waiting.append(last)
    return waiting


def latest_reviews(reviews, author):
    """The last review of each person that approves or asks for changes."""
    latest = {}
    for r in reviews:
        login = (r.get("user") or {}).get("login")
        if login and login != author and r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[login] = r
    return latest


def collect(gh, ref, now=None):
    now = now or datetime.now(timezone.utc)
    owner, repo, number = parse_ref(ref)
    if not number:
        raise GitHubError("give a pull request: owner/repo#45")
    base = f"/repos/{owner}/{repo}"
    pr = gh.get(f"{base}/pulls/{number}")
    author, sha = (pr.get("user") or {}).get("login", ""), pr["head"]["sha"]
    out = {"pr": f"{owner}/{repo}#{number}", "title": pr["title"], "url": pr["html_url"], "todo": [], "person": [], "info": []}
    if pr["state"] == "closed":
        out["result"] = "merged" if pr.get("merged_at") else "closed without merging"
        return out

    comments, _ = gh.get_first_and_last(f"{base}/issues/{number}/comments")
    inline, _ = gh.get_first_and_last(f"{base}/pulls/{number}/comments")
    reviews, _ = gh.get_first_and_last(f"{base}/pulls/{number}/reviews")
    checks = gh.get(f"{base}/commits/{sha}/check-runs", per_page=100).get("check_runs") or []
    statuses = gh.get(f"{base}/commits/{sha}/status").get("statuses") or []

    for login, review in latest_reviews(reviews, author).items():
        if review["state"] == "CHANGES_REQUESTED":
            out["todo"].append({"what": f"@{login} asked for changes {ago(review['submitted_at'], now)} days ago: {short(review.get('body'))}".rstrip(": "),
                                "url": review["html_url"]})
        elif review["state"] == "APPROVED":
            out["info"].append(f"approved by @{login}")
    for c in open_threads([c for c in inline if not is_bot(c.get("user"))], author):
        old = " (on an older version of the code)" if c.get("position") is None else ""
        out["todo"].append({"what": f"no answer yet to @{c['user']['login']} on {c['path']}{old}: {short(c['body'])}", "url": c["html_url"]})
    talk = [c for c in comments if not is_bot(c.get("user"))]
    answered = max([c["created_at"] for c in talk if c["user"]["login"] == author], default="")
    for c in talk:
        if c["user"]["login"] != author and c["created_at"] > answered and ("?" in c["body"] or c.get("author_association") in MAINTAINER):
            out["todo"].append({"what": f"no answer yet to @{c['user']['login']}: {short(c['body'])}", "url": c["html_url"]})

    pending = 0
    for name, state, url in ([(c["name"], c.get("conclusion") or c["status"], c.get("html_url")) for c in checks] +
                             [(s["context"], s["state"], s.get("target_url")) for s in statuses]):
        if LEGAL.search(name) and state in BAD | {"action_required", "pending"}:
            out["person"].append({"what": f"{name} is not done. Reading and signing it is the person's own decision", "url": url or pr["html_url"]})
        elif state in BAD:
            out["todo"].append({"what": f"check failed: {name}. Read its log, compare with the default branch before you blame your change", "url": url or pr["html_url"]})
        elif state in ("queued", "in_progress", "pending", "waiting", "requested"):
            pending += 1
        elif state == "action_required":
            out["info"].append(f"{name} waits for a maintainer to approve the workflow run")
    if not checks and not statuses:
        out["info"].append("no checks have run. For first contributions a maintainer often has to approve the workflows")
    elif pending:
        out["info"].append(f"{pending} checks are still running")
    if pr.get("mergeable") is False or pr.get("mergeable_state") == "dirty":
        out["todo"].append({"what": f"merge conflict with {pr['base']['ref']}", "url": pr["html_url"]})
    if pr.get("draft"):
        out["info"].append("still a draft, most maintainers do not review drafts")

    touched = [pr["created_at"]] + [c["created_at"] for c in talk + inline] + [r["submitted_at"] for r in reviews if r.get("submitted_at")]
    out["quiet_days"] = ago(max(touched), now)
    _, mine = gh.search("issues", f"repo:{owner}/{repo} is:pr is:open author:{author}", per_page=5)
    out["open_by_author"] = mine
    if mine > 2:
        out["info"].append(f"{mine} pull requests of @{author} are open here. Finish these before the next one")
    out["result"] = "waiting for you" if out["todo"] or out["person"] else "waiting for the maintainers"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Show what a pull request is waiting for.")
    ap.add_argument("pr", help="owner/repo#45 or a link")
    ap.add_argument("--max-requests", type=int, default=15, help="API request budget (default 15)")
    ap.add_argument("--json", action="store_true", help="machine readable output")
    args = ap.parse_args(argv)
    gh = GitHub(budget=args.max_requests)
    try:
        out = collect(gh, args.pr)
    except GitHubError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    code = 2 if out["result"] in ("merged", "closed without merging") else 3 if out["todo"] or out["person"] else 0
    if args.json:
        print(json.dumps(dict(out, exit_code=code), indent=2))
        return code
    print(f"{out['pr']}: {out['title']}\n{out['url']}\n")
    for item in out["todo"]:
        print(f"TODO    {item['what']}\n        {item['url']}")
    for item in out["person"]:
        print(f"PERSON  {item['what']}\n        {item['url']}")
    for text in out["info"]:
        print(f"INFO    {text}")
    print(f"\nResult: {out['result']}." + advice(out))
    print(gh.footer())
    return code


def advice(out):
    if out["result"] == "merged":
        return " Say thanks, delete the branch."
    if out["result"] == "closed without merging":
        return " Read the reason, say thanks, and do not reopen it as a new one."
    if out["result"] == "waiting for you":
        return " Answer every point, in the pull request, in your own words."
    quiet = out["quiet_days"]
    if quiet < 14:
        return f" Quiet for {quiet} days, which is normal. Do not ping."
    return f" Quiet for {quiet} days. One short, friendly question is fine, then leave it."


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    sys.exit(main())
