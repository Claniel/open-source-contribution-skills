#!/usr/bin/env python3
"""Find open bugs that are worth fixing, and check one issue before you start.

    python3 issue_scout.py list owner/repo                      # the best open issues of a project
    python3 issue_scout.py list owner/repo --label "good first issue"
    python3 issue_scout.py check owner/repo#123                 # is this one ready to work on?

"list" makes one search request and reads the timeline of the best few
issues. "check" makes three requests. Both look at the settings of the project
first: some projects accept pull requests only from collaborators. Every verdict comes with its reasons:

    READY   open, free, clear enough to start
    ASK     something has to be cleared up first (ask in the issue)
    TAKEN   assigned, claimed lately, or a pull request is open
    SKIP    closed, locked, declined, or not a bug report

Exit codes: 0 READY, 3 ASK, 2 TAKEN or SKIP or a project that takes no outside
pull requests, 1 the check failed. "list" uses 0, 2 and 1.
Standard library only. Works without a token, uses GITHUB_TOKEN when set.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from github_api import GitHub, GitHubError, parse_ref  # noqa: E402

# Most of these patterns come from github.com/Claniel/fixhunt, which scans many
# projects and trackers at once. Here they judge one project or one issue.
MAINTAINER = {"OWNER", "MEMBER", "COLLABORATOR"}
BUG_LABEL = re.compile(r"(?<!first-)(?<!first )bug(?!zilla)|crash|regression|defect|broken|exception", re.I)
NOT_BUG_LABEL = re.compile(r"enhancement|feature|suggestion|question|discussion|idea|proposal|\brfc\b|support", re.I)
DECLINED_LABEL = re.compile(r"won'?t[- ]?fix|invalid|duplicate|not a bug|works? as intended|working as intended|as designed|by design|not planned|"
                            r"can'?t reproduce|cannot reproduce|upstream|third[- ]party|spam|abandoned", re.I)
BLOCKED_LABEL = re.compile(r"needs?[- ]?(?:more )?(?:info\w*|feedback|repro\w*|response|details|triage|design|decision|discussion|investigation)|"
                           r"waiting|awaiting|blocked|on hold|unconfirmed|untriaged|stale", re.I)
CONFIRMED_LABEL = re.compile(r"(?<!un)confirmed|accepted|(?<!un)triaged|verified|reproduced|reproducible|\bready\b", re.I)
WELCOME_LABEL = re.compile(r"good[- ]first|help[- ]wanted|beginner|\beasy\b|first[- ]timers?|contributions?[- ]welcome|up[- ]for[- ]grabs|pr[- ]welcome", re.I)
STEPS = re.compile(r"steps to reproduce|to reproduce|reproduction|how to reproduce|minimal (?:example|repro)|^\s*1[.)]\s+\S|```", re.I | re.M)
EXPECTED = re.compile(r"\bexpected\b|\bshould (?:be|have|return|not|print|show|work)\b|\binstead of\b|\bactual(?:ly)?\b", re.I)
TRACE = re.compile(r"\w(?:Exception|Error)\b(?::|\s+in thread)|^\s*at [\w$.<>/]+\(|Traceback \(most recent call last\)|^panic:", re.M)
CLAIM = re.compile(
    r"\b(?:i'?d like to|i would like to|i want to|i'?d love to|can i|could i|may i|let me|i'?ll|i will|i'?m going to|i am going to)\s+"
    r"(?:work on|take|tackle|pick up|pick (?:this|it) up|fix|handle|look into|give it a|submit|open|make|send|create|implement)\b|"
    r"\bassign (?:this|it|me)\b|\b(?:i'?m|i am) (?:working on|on it|looking into)\b|\bworking on (?:this|it|a fix|a pr|a patch)\b|"
    r"\bpr (?:coming|incoming|soon)\b|\bi have a fix\b", re.I)
WELCOME = re.compile(r"\b(?:prs?|pull requests?|patch(?:es)?|contributions?) (?:are |is |would be |very )*welcome|"
                     r"feel free to (?:open|submit|make|send|create|work|take|pick)|happy to (?:accept|review|merge)|go ahead|go for it", re.I)
CONFIRMS = re.compile(r"\b(?:can|could|able to|was able to) (?:confirm|reproduce)|\bconfirmed\b|\bthis is a bug\b|\bvalid bug\b|\breproduced\b", re.I)
DECLINES = re.compile(r"\b(?:works? as (?:intended|designed)|working as intended|by design|not a bug|won'?t (?:fix|be fix\w*)|"
                      r"we (?:don'?t|do not) (?:want|plan)|out of scope|duplicate of)\b", re.I)
FIXED = re.compile(r"\b(?:fixed (?:in|by|with|on)|(?:should be|is|already|been) fixed|resolved (?:in|by))\b", re.I)
UNDECIDED = re.compile(r"\bnot sure (?:if|whether|what|how) (?:we|this|the)|\bneeds? (?:a )?(?:design|decision|discussion|more thought)|\bbreaking change\b|"
                       r"\bopen question\b|\bwe (?:need|have) to (?:decide|discuss)\b", re.I)


def days_ago(text, now):
    return max(0, (now - datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)).days)


def shorten(text, width):
    return text if len(text) <= width else text[:width - 3].rsplit(" ", 1)[0] + "..."


def judge(issue, events, now=None, claim_days=60):
    """Return {verdict, score, reasons}. events is the issue timeline, or None when it was not read."""
    now = now or datetime.now(timezone.utc)
    labels = [l["name"] if isinstance(l, dict) else l for l in issue.get("labels") or []]
    kind = ((issue.get("type") or {}).get("name") or "").lower()
    title, body = issue["title"], issue.get("body") or ""
    level, score, reasons = 0, 50, []     # level: 0 ready, 1 ask, 2 taken, 3 skip

    def say(points, text, at_least=0):
        nonlocal level, score
        score += points
        level = max(level, at_least)
        reasons.append(("+" if points > 0 else "-" if points < 0 or at_least else " ") + " " + text)

    def first(rx):
        return next((name for name in labels if rx.search(name)), None)

    if issue["state"] != "open":
        say(-50, f"closed ({(issue.get('state_reason') or 'no reason').replace('_', ' ')})", 3)
    if issue.get("locked"):
        say(-30, "the conversation is locked", 3)
    if first(DECLINED_LABEL):
        say(-40, f"labelled {first(DECLINED_LABEL)}", 3)
    if issue.get("assignees"):
        say(-30, "assigned to " + ", ".join("@" + a["login"] for a in issue["assignees"]), 2)

    if first(BUG_LABEL) or kind == "bug":
        say(15, f"marked as a bug ({first(BUG_LABEL) or 'issue type'})")
    elif first(NOT_BUG_LABEL) or kind in ("feature", "enhancement"):
        say(-15, f"a feature or question ({first(NOT_BUG_LABEL) or kind}), agree on the design first", 1)
    if first(CONFIRMED_LABEL):
        say(15, f"labelled {first(CONFIRMED_LABEL)}")
    if first(WELCOME_LABEL):
        say(10, f"labelled {first(WELCOME_LABEL)}")
    if first(BLOCKED_LABEL):
        say(-20, f"labelled {first(BLOCKED_LABEL)}", 1)

    if STEPS.search(body):
        say(10, "has steps or an example to reproduce it")
    else:
        say(-10, "no steps to reproduce in the report")
    if TRACE.search(body):
        say(5, "has an error message or stack trace")
    if EXPECTED.search(title + "\n" + body):
        say(5, "says what should happen")
    elif not first(CONFIRMED_LABEL):
        say(-10, "does not say what should happen, ask before you decide it yourself", 1)

    if events is not None:
        judge_events(issue, events, say, now, claim_days)
    quiet = days_ago(issue["updated_at"], now)
    if quiet > 365:
        say(-10, f"quiet for {quiet // 365} year(s), check that it still happens on the newest version")
    elif quiet <= 60:
        say(5, "active in the last two months")
    if issue.get("comments", 0) > 20:
        say(-10, f"{issue['comments']} comments, often a sign of a hard or disputed topic")
    return {"verdict": ("READY", "ASK", "TAKEN", "SKIP")[level], "score": max(0, min(100, score)), "reasons": reasons}


def judge_events(issue, events, say, now, claim_days):
    claim, helper_said = None, set()
    for ev in events:
        kind = ev.get("event")
        source = (ev.get("source") or {}).get("issue") or {}
        if kind == "cross-referenced" and source.get("pull_request"):
            home = (source.get("repository") or {}).get("full_name")
            if home and not issue["html_url"].lower().startswith(f"https://github.com/{home.lower()}/"):
                continue
            name = f"pull request #{source['number']}"
            if source["state"] == "open":
                say(-40, f"open {name} is linked: {source['html_url']}", 2)
            elif source["pull_request"].get("merged_at"):
                say(-20, f"merged {name} mentions it, check if it is fixed already: {source['html_url']}", 1)
            else:
                say(0, f"{name} was closed without merging, read why: {source['html_url']}", 1)
        elif kind == "referenced" and ev.get("commit_id") and issue["url"].split("/issues/")[0] + "/" in (ev.get("commit_url") or ""):
            say(-10, f"commit {ev['commit_id'][:10]} mentions it, check if it is fixed already", 1)
        elif kind == "commented":
            text = re.sub(r"^>.*$", "", ev.get("body") or "", flags=re.M)
            who = (ev.get("user") or {}).get("login") or "someone"
            if who.endswith("[bot]"):
                continue
            helper = ev.get("author_association") in MAINTAINER
            if CLAIM.search(text):
                claim = (who, days_ago(ev["created_at"], now))
            if not helper:
                if CONFIRMS.search(text) and "other" not in helper_said:
                    helper_said.add("other")
                    say(5, "somebody else can reproduce it")
                continue
            for key, rx, points, words, floor in (
                    ("welcome", WELCOME, 15, "a maintainer says a pull request is welcome", 0),
                    ("confirm", CONFIRMS, 10, "a maintainer confirmed it", 0),
                    ("decline", DECLINES, -40, "a maintainer comment sounds like a no or a duplicate", 1),
                    ("fixed", FIXED, -30, "a maintainer comment says it may be fixed", 1),
                    ("undecided", UNDECIDED, -15, "a maintainer is not sure yet what the right behaviour is", 1)):
                if rx.search(text) and key not in helper_said:
                    helper_said.add(key)
                    say(points, f"{words}: {ev.get('html_url', '')}", floor)
    if claim and claim[1] <= claim_days:
        say(-30, f"@{claim[0]} offered to work on it {claim[1]} days ago", 2)
    elif claim:
        say(-5, f"@{claim[0]} offered to work on it {claim[1]} days ago and nothing followed, ask if it is free", 1)


def closed_door(gh, owner, repo):
    """Why nobody from outside can open a pull request here, or ''."""
    meta = gh.get(f"/repos/{owner}/{repo}")
    if meta.get("archived"):
        return "the repository is archived, nothing can be merged"
    if meta.get("has_pull_requests") is False:
        return "pull requests are turned off in this repository"
    if meta.get("pull_request_creation_policy") == "collaborators_only":
        return "only collaborators can open pull requests here. Comments and reproductions in the issues still help"
    return ""


def cmd_check(gh, args):
    owner, repo, number = parse_ref(args.issue)
    if not number:
        raise GitHubError("give an issue: owner/repo#123")
    issue = gh.get(f"/repos/{owner}/{repo}/issues/{number}")
    if issue.get("pull_request"):
        raise GitHubError(f"#{number} is a pull request")
    events, cut = gh.get_first_and_last(f"/repos/{owner}/{repo}/issues/{number}/timeline")
    result = judge(issue, events, claim_days=args.claim_days)
    door = closed_door(gh, owner, repo)
    if door:
        result["reasons"].insert(0, "- " + door)
        result["verdict"] = "SKIP" if result["verdict"] in ("READY", "ASK") else result["verdict"]
    if cut:
        result["reasons"].append("  only the first and last 100 events were read")
    code = {"READY": 0, "ASK": 3}.get(result["verdict"], 2)
    if args.json:
        print(json.dumps(dict(result, issue=f"{owner}/{repo}#{number}", title=issue["title"], url=issue["html_url"], exit_code=code), indent=2))
        return code
    print(f"{result['verdict']}  {owner}/{repo}#{number}: {issue['title']}\n       {issue['html_url']}")
    for line in result["reasons"]:
        print(f"  {line}")
    print("\n" + {"READY": "Next: read the contribution rules, look for duplicate work, then reproduce it.",
                  "ASK": "Next: clear up the '-' lines first, usually with one short question in the issue.",
                  "TAKEN": "Next: leave it to them. A review or a test of their fix helps more than a second pull request.",
                  "SKIP": "Next: pick another issue."}[result["verdict"]])
    print(gh.footer())
    return code


def cmd_list(gh, args):
    owner, repo, _ = parse_ref(args.repo)
    door = closed_door(gh, owner, repo)
    if door and not args.anyway:
        print(json.dumps([]) if args.json else f"STOP  {owner}/{repo}: {door}.\n\nPick another project, or use --anyway to see the issues.")
        return 2
    query = f"repo:{owner}/{repo} is:issue is:open no:assignee -linked:pr"
    query += "".join(f' label:"{label}"' for label in args.label)
    items, total = gh.search("issues", query, per_page=100)
    first = sorted(((judge(i, None), i) for i in items), key=lambda x: (x[0]["verdict"] != "READY", -x[0]["score"]))
    rows = []
    for result, issue in first[:args.limit * 3]:
        if result["verdict"] == "SKIP":
            continue
        events, _ = gh.get_first_and_last(f"/repos/{owner}/{repo}/issues/{issue['number']}/timeline")
        rows.append((judge(issue, events, claim_days=args.claim_days), issue))
        if sum(1 for r, _ in rows if r["verdict"] == "READY") >= args.limit:
            break
    rows.sort(key=lambda x: (("READY", "ASK", "TAKEN", "SKIP").index(x[0]["verdict"]), -x[0]["score"]))
    if args.json:
        print(json.dumps([dict(r, number=i["number"], title=i["title"], url=i["html_url"], updated=i["updated_at"][:10]) for r, i in rows], indent=2))
        return 0
    print(f"{owner}/{repo}: {total} open issues without assignee or linked pull request" + (f" and label {', '.join(args.label)}" if args.label else ""))
    for result, issue in rows:
        if result["verdict"] in ("TAKEN", "SKIP"):
            continue
        print(f"\n{result['verdict']:<5} {result['score']:>3}  #{issue['number']} {shorten(issue['title'], 100)}\n           {issue['html_url']}")
        for line in result["reasons"][:6]:
            print(f"           {line}")
    hidden = sum(1 for r, _ in rows if r["verdict"] in ("TAKEN", "SKIP"))
    print(f"\n{len(rows)} read closely, {hidden} of them hidden as taken or declined. Pick one, not five, and run 'check' on it.")
    print(gh.footer())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find open issues worth fixing, or check one issue before you start.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--claim-days", type=int, default=60, help="an offer to work on it counts for this many days (default 60)")
    common.add_argument("--max-requests", type=int, default=25, help="API request budget (default 25)")
    common.add_argument("--json", action="store_true", help="machine readable output")
    sub = ap.add_subparsers(dest="command", required=True)
    one = sub.add_parser("list", parents=[common], help="the best open issues of a project")
    one.add_argument("repo", help="owner/repo or a link")
    one.add_argument("--label", action="append", default=[], help="only issues with this label (can repeat)")
    one.add_argument("--limit", type=int, default=5, help="how many ready issues to find (default 5)")
    one.add_argument("--anyway", action="store_true", help="list the issues of a project that takes no outside pull requests too")
    two = sub.add_parser("check", parents=[common], help="check one issue")
    two.add_argument("issue", help="owner/repo#123 or a link")
    args = ap.parse_args(argv)
    gh = GitHub(budget=args.max_requests)
    try:
        return cmd_list(gh, args) if args.command == "list" else cmd_check(gh, args)
    except GitHubError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    sys.exit(main())
