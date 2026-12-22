#!/usr/bin/env python3
"""Is somebody already fixing this issue, or is it fixed already?

    python3 check_duplicates.py owner/repo#123
    python3 check_duplicates.py owner/repo#123 --files src/parser.py tests/test_parser.py
    python3 check_duplicates.py owner/repo#123 --files-from-git origin/main

Many pull requests never mention the issue number, so this looks in five ways:
links on the issue itself, pull requests that contain the number, pull
requests with the same keywords, open pull requests that touch the same files,
and commits since the issue was opened. Run it before you write code and again
right before you open the pull request.

Exit codes: 0 nothing found, 2 stop (an open pull request or a merged fix
covers it), 3 read the listed items first, 1 the check failed.

Standard library only. Without a token it makes about 15 requests of the 60
that GitHub allows per hour. With GITHUB_TOKEN it reads the files of all open
pull requests in a few GraphQL queries.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from github_api import BudgetSpent, GitHub, GitHubError, NotFound, RateLimited, parse_ref  # noqa: E402

STOP_WORDS = set("""a about above add added adding after all allow also always an and any app are as at be because been before bug bugs build but by call
can cannot case cause causes change code could crash crashes data default do does doesn doesnt don dont during each error errors even every example except
expected fail failed failing fails failure feature file files fix fixed for from function get gets getting give given gives go got had has have how i if in
incorrect incorrectly instead into invalid is isn isnt issue it its just like line lines make may method missing more most my need needs new no not now of
off on one only option or other our out over past end start first last half possible problem properly raise raises regression report request return returned returning returns run
running same see seems set should show shows since so some still support than that the their them then there these they this through throw throws to too try
trying type under unexpected unexpectedly up update upon us use used user users using value values version via want was way we well were what when where which while
who why will with without won wont work working works would wrong you your""".split())
CODE_WORD = re.compile(r"`([^`\n]{2,60})`|\b([A-Za-z_][\w]*(?:(?:\.|::|->|/)[A-Za-z_]\w*)+)\b|\b(\w*[a-z][A-Z]\w*|\w+_\w+)\b|(?<![\w-])(--?[a-z][\w-]{2,})\b")
CLOSES = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
CLAIM = re.compile(
    r"\b(?:i'?d like to|i would like to|i want to|can i|could i|may i|let me|i'?ll|i will|i'?m going to|i am going to)\s+"
    r"(?:work on|take|tackle|pick up|fix|handle|submit|open|make|send|create|implement|give it a)\b|"
    r"\bassign (?:this|it|me)\b|\b(?:i'?m|i am) (?:working on|on it)\b|\bworking on (?:this|it|a fix|a pr|a patch)\b|"
    r"\bpr (?:coming|incoming|soon)\b|\bi have a fix\b", re.I)
STOP, LOOK, NOTE = "STOP", "LOOK", "NOTE"
OPEN_PRS = """query($owner:String!,$repo:String!,$after:String){repository(owner:$owner,name:$repo){pullRequests(states:OPEN,first:50,after:$after,
orderBy:{field:UPDATED_AT,direction:DESC}){totalCount pageInfo{hasNextPage endCursor} nodes{number title body isDraft createdAt updatedAt url
headRefName author{login} files(first:100){nodes{path}}}}}}"""


def parse_time(text):
    return datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def keywords(title, body="", limit=4):
    """The words of an issue title that are rare enough to search for. Code names come first."""
    codes, words = [], []
    body = re.sub(r"<!--.*?-->|https?://\S+", " ", body, flags=re.S)
    for source in (title, " ".join(re.findall(r"`[^`\n]{3,40}`", body[:3000]))):
        for groups in CODE_WORD.findall(source):
            term = next(g for g in groups if g).strip("`.() ")
            term = re.sub(r"\(.*$", "", term)
            if 3 <= len(term) <= 40 and re.match(r"^[\w.:/-]+$", term) and term.lower() not in STOP_WORDS:
                codes.append(term)
        if codes:
            break
    plain = re.sub(r"`[^`]*`|\[[^\]]*\]", " ", title)
    for word in re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", plain):
        if word.lower() not in STOP_WORDS and not any(word.lower() in c.lower() for c in codes):
            words.append(word)
    return list(dict.fromkeys(codes))[:2], list(dict.fromkeys(words))[:limit]


def mentions(text, number, repo=""):
    """'closes', 'mentions' or '' for how a text refers to an issue number."""
    other = rf"github\.com/(?!{re.escape(repo)}/)[\w.-]+/[\w.-]+/(?:issues|pull)/{number}\b"     # "#12" that links to another project
    text = re.sub(rf"\[[^\]]*\]\((?:https?://)?{other}[^)]*\)|<a [^>]*{other}[^>]*>.*?</a>", " ", text or "", flags=re.I)
    ref = rf"(?:(?<![\w/])(?:{re.escape(repo)})?#|\bGH-|github\.com/{re.escape(repo)}/issues/){number}\b"
    if re.search(rf"\b{CLOSES}:?\s+(?:issue\s+)?(?:https?://)?{ref}", text, re.I):
        return "closes"
    return "mentions" if re.search(ref, text, re.I) else ""


class Finder:
    def __init__(self, gh, owner, repo, number, files=(), words=None, days=365, max_prs=10):
        self.gh, self.repo, self.number = gh, f"{owner}/{repo}", number
        self.files = [f.replace("\\", "/") for f in files]
        self.words, self.days, self.max_prs = words, days, max_prs
        self.prs = {}        # number -> record
        self.others = []     # commits, claims, state of the issue
        self.searched, self.skipped, self.cut_short = [], [], False

    def add_pr(self, item, reason, weight):
        rec = self.prs.setdefault(item["number"], {"number": item["number"], "reasons": [], "weight": 0, "title": "", "state": "", "url": ""})
        rec.update({k: v for k, v in item.items() if v})
        if reason not in rec["reasons"]:
            rec["reasons"].append(reason)
            rec["weight"] += weight

    def other(self, level, text, url=""):
        self.others.append({"level": level, "text": text, "url": url})

    def step(self, name, func):
        try:
            func()
            self.searched.append(name)
        except NotFound:
            self.skipped.append(f"{name}: not available")
        except (BudgetSpent, RateLimited) as exc:     # keep what was found so far, and say that it is not complete
            self.cut_short = True
            self.skipped.append(f"{name}: {exc}")

    def run(self):
        self.issue = self.gh.get(f"/repos/{self.repo}/issues/{self.number}")
        if self.issue.get("pull_request"):
            raise GitHubError(f"#{self.number} is a pull request, give the issue number")
        self.title, self.body = self.issue["title"], self.issue.get("body") or ""
        self.created = parse_time(self.issue["created_at"])
        self.since = max(self.created, datetime.now(timezone.utc) - timedelta(days=self.days))
        codes, words = keywords(self.title, self.body)
        self.terms = self.words or codes + words
        if self.issue["state"] == "closed":
            self.other(STOP, f"the issue is closed ({(self.issue.get('state_reason') or 'no reason given').replace('_', ' ')})", self.issue["html_url"])
        if self.issue.get("assignees"):
            self.other(LOOK, "the issue is assigned to " + ", ".join("@" + a["login"] for a in self.issue["assignees"]), self.issue["html_url"])
        self.step("links and comments on the issue", self.timeline)
        self.step(f"pull requests with the number {self.number}", self.by_number)
        if self.terms:
            self.step("pull requests with the words " + ", ".join(self.terms), lambda: self.by_words(codes, words))
        if self.files:
            self.step(f"commits since {self.since:%Y-%m-%d} that touch the files", self.commits)
            self.step("open pull requests that touch the files", self.by_files)
        else:
            self.skipped.append("files: none given. Run again with --files or --files-from-git, this finds pull requests that never mention the issue")
        return self

    # the five ways

    def timeline(self):
        events, cut = self.gh.get_first_and_last(f"/repos/{self.repo}/issues/{self.number}/timeline")
        if cut:
            self.skipped.append("comments: only the first and last 100 events were read")
        claim = None
        for ev in events:
            kind = ev.get("event")
            source = (ev.get("source") or {}).get("issue") or {}
            if kind == "cross-referenced" and source.get("pull_request"):
                home = (source.get("repository") or {}).get("full_name", self.repo)
                if home.lower() == self.repo.lower():
                    self.found(source, "linked on the issue")
                elif home.split("/")[-1].lower() == self.repo.split("/")[-1].lower() and source["state"] == "open":
                    self.other(NOTE, f"open pull request inside a fork: {home}#{source['number']}. Somebody may be preparing a fix", source["html_url"])
            elif kind == "referenced" and ev.get("commit_id"):
                url = ev.get("commit_url") or ""
                if f"/{self.repo.lower()}/" in url.lower():
                    self.other(LOOK, f"commit {ev['commit_id'][:10]} mentions the issue",
                               f"https://github.com/{self.repo}/commit/{ev['commit_id']}")
            elif kind == "commented" and CLAIM.search(ev.get("body") or ""):
                claim = ev
        if claim:
            age = (datetime.now(timezone.utc) - parse_time(claim["created_at"])).days
            self.other(LOOK, f"@{(claim.get('user') or {}).get('login', 'someone')} offered to work on it {age} days ago", claim.get("html_url", ""))

    def found(self, item, reason):
        if is_bot(item):
            return
        how = mentions(f"{item['title']}\n{item.get('body') or ''}", self.number, self.repo)
        self.add_pr(self.slim(item), "says it fixes this issue" if how == "closes" else reason, 10 if how == "closes" else 4)

    @staticmethod
    def slim(item):
        pull = item.get("pull_request") or {}
        state = "merged" if pull.get("merged_at") or item.get("merged_at") else item["state"].lower()
        return {"number": item["number"], "title": item["title"], "state": state, "url": item.get("html_url") or item.get("url"),
                "draft": bool(item.get("draft")), "body": item.get("body") or "", "updated": (item.get("updated_at") or "")[:10],
                "closed": (item.get("closed_at") or "")[:10]}

    def by_number(self):
        items, _ = self.gh.search("issues", f"repo:{self.repo} is:pr {self.number}")
        for item in items:
            if mentions(f"{item['title']}\n{item.get('body') or ''}", self.number, self.repo):
                self.found(item, "mentions the issue number")

    def by_words(self, codes, words):
        queries = [self.words] if self.words else [q for q in (codes[:1] + words[:2], words[:3]) if q]
        seen = set()
        for query in queries[:2]:
            text = " ".join(f'"{w}"' if re.search(r"\W", w) else w for w in query)
            if text in seen:
                continue
            seen.add(text)
            items, _ = self.gh.search("issues", f"repo:{self.repo} is:pr {text} in:title,body")
            for item in items:
                hits = self.overlap(item["title"])
                old = item["state"] == "closed" and parse_time(item["closed_at"]) < self.created
                if hits and not old and not is_bot(item):
                    self.add_pr(self.slim(item), "title shares: " + ", ".join(hits), min(2 * len(hits), 6))

    def overlap(self, text):
        low = text.lower()
        return [t for t in self.terms if re.search(rf"(?<!\w){re.escape(t.lower())}", low)]

    def commits(self):
        for path in self.files[:5]:
            items = self.gh.get(f"/repos/{self.repo}/commits", path=path, since=f"{self.since:%Y-%m-%dT%H:%M:%SZ}", per_page=30)
            for item in items:
                message = item["commit"]["message"]
                first = message.splitlines()[0]
                how, hits = mentions(message, self.number, self.repo), self.overlap(message)
                if how or hits or re.search(r"\bfix", first, re.I):
                    why = "mentions the issue" if how else "shares: " + ", ".join(hits) if hits else "a fix in the same file"
                    level = STOP if how == "closes" else LOOK if how or len(hits) >= 2 else NOTE
                    text = f"commit {item['sha'][:10]} on {path}: {first[:90]} ({why})"
                    if not any(item["sha"][:10] in o["text"] for o in self.others):
                        self.other(level, text, item["html_url"])

    def by_files(self):
        if self.gh.token:
            open_prs, total = self.open_with_graphql()
        else:
            open_prs, total = self.open_with_rest()
        for pr in open_prs:
            shared = [f for f in self.files if f in pr["files"]]
            if shared:
                self.add_pr(pr, "touches " + ", ".join(shared), 4 if any(not is_test(f) for f in shared) else 1)
                hits = self.overlap(pr["title"] + " " + (pr.get("body") or ""))
                if hits:
                    self.add_pr(pr, "text shares: " + ", ".join(hits), min(2 * len(hits), 4))
        if len(open_prs) < total:
            self.skipped.append(f"open pull requests: read the files of {len(open_prs)} of {'up to ' if not self.gh.token and total > 100 else ''}{total}" +
                                ("" if self.gh.token else ". Set GITHUB_TOKEN to read all of them"))

    def open_with_graphql(self):
        out, after, total = [], None, 0
        owner, repo = self.repo.split("/")
        for _ in range(8):   # up to 400 open pull requests
            page = self.gh.graphql(OPEN_PRS, owner=owner, repo=repo, after=after)["repository"]["pullRequests"]
            total = page["totalCount"]
            for n in page["nodes"]:
                out.append({"number": n["number"], "title": n["title"], "state": "open", "url": n["url"], "draft": n["isDraft"], "body": n["body"],
                            "updated": n["updatedAt"][:10], "files": [f["path"] for f in (n["files"] or {}).get("nodes") or []]})
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
        return out, total

    def open_with_rest(self):
        items, links = self.gh.get_page(f"/repos/{self.repo}/pulls", state="open", per_page=100, sort="updated", direction="desc")
        total = len(items)
        if "last" in links:
            total = int(re.search(r"[?&]page=(\d+)", links["last"]).group(1)) * 100
        stems = {re.sub(r"\.\w+$", "", f.rsplit("/", 1)[-1]).lower() for f in self.files}

        def closeness(pr):
            text = f"{pr['title']} {pr['head'].get('ref', '')} {pr.get('body') or ''}"
            known = pr["number"] in self.prs
            return (known, len(self.overlap(text)) + sum(1 for s in stems if s in text.lower()), pr["updated_at"])

        out = []
        for pr in sorted(items, key=closeness, reverse=True)[:self.max_prs]:
            files = self.gh.get(f"/repos/{self.repo}/pulls/{pr['number']}/files", per_page=100)
            out.append(dict(self.slim(pr), files=[f["filename"] for f in files]))
        return out, total

    # the answer

    def results(self):
        rows = []
        for pr in sorted(self.prs.values(), key=lambda p: (-p["weight"], -p["number"])):
            closes = "says it fixes this issue" in pr["reasons"]
            if pr["state"] == "open":
                level = STOP if closes else LOOK if pr["weight"] >= 4 else NOTE
            elif pr["state"] == "merged":
                level = STOP if closes else LOOK if pr["weight"] >= 4 else NOTE
            else:
                level = LOOK if closes or pr["weight"] >= 4 else NOTE
            state = "draft" if pr.get("draft") and pr["state"] == "open" else pr["state"]
            hint = {"closed": "closed without merging, read why", "merged": "merged, check if it is released"}.get(pr["state"], "")
            text = f"{state} pull request #{pr['number']}: {pr['title'][:90]} ({'; '.join(pr['reasons'])}){'. ' + hint if hint else ''}"
            rows.append({"level": level, "text": text, "url": pr["url"], "number": pr["number"], "state": pr["state"]})
        rows += self.others
        rows.sort(key=lambda r: (STOP, LOOK, NOTE).index(r["level"]))
        return rows


def is_bot(item):
    """Dependency bots paste changelogs of other projects, full of numbers that mean something else."""
    user = item.get("user") or {}
    return user.get("type") == "Bot" or (user.get("login") or "").endswith("[bot]")


def is_test(path):
    return bool(re.search(r"(?:^|/)(?:tests?|specs?|__tests__)/|(?:^|/)test_|[._-](?:test|spec)\.|(?:Test|Tests|Spec)\.\w+$", path))


def verdict(rows, cut_short=False):
    levels = [r["level"] for r in rows]
    if STOP in levels:
        return 2, "STOP. Somebody has this covered, or it is fixed. Read the STOP lines. Offer a review or pick another issue."
    if LOOK in levels:
        return 3, "READ the LOOK items first. Any of them can be the same work."
    if cut_short:
        return 3, "nothing found so far, but the search was cut short. Run it again later, or set GITHUB_TOKEN."
    return 0, "no overlap found in what was searched. Search again right before you open the pull request."


def files_from_git(base):
    out = []
    for args in (["diff", "--name-only", f"{base}...HEAD"], ["diff", "--name-only", "HEAD"], ["ls-files", "--others", "--exclude-standard"]):
        proc = subprocess.run(["git", *args], capture_output=True, text=True)
        if proc.returncode != 0:
            raise GitHubError(f"git {' '.join(args)}: {proc.stderr.strip()[:200]}")
        out += proc.stdout.splitlines()
    return sorted(set(out))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Look for pull requests and commits that already cover an issue.")
    ap.add_argument("issue", help="owner/repo#123 or a link to the issue")
    ap.add_argument("--files", nargs="+", default=[], metavar="PATH", help="files the fix touches or would touch")
    ap.add_argument("--files-from-git", metavar="BASE", help="take the files from your branch, compared with BASE (for example origin/main)")
    ap.add_argument("--words", nargs="+", help="search words, when the ones from the title are not good")
    ap.add_argument("--days", type=int, default=365, help="how far back to look at commits (default 365)")
    ap.add_argument("--max-prs", type=int, default=10, help="without a token: read the files of this many open pull requests (default 10)")
    ap.add_argument("--max-requests", type=int, default=30, help="API request budget (default 30)")
    ap.add_argument("--json", action="store_true", help="machine readable output")
    args = ap.parse_args(argv)
    gh = GitHub(budget=args.max_requests)
    try:
        owner, repo, number = parse_ref(args.issue)
        if not number:
            raise GitHubError("give an issue: owner/repo#123")
        files = list(args.files) + (files_from_git(args.files_from_git) if args.files_from_git else [])
        finder = Finder(gh, owner, repo, number, files, args.words, args.days, args.max_prs).run()
    except GitHubError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    rows = finder.results()
    code, text = verdict(rows, finder.cut_short)
    if args.json:
        print(json.dumps({"issue": f"{finder.repo}#{number}", "title": finder.title, "exit_code": code, "result": text, "findings": rows,
                          "searched": finder.searched, "not_searched": finder.skipped}, indent=2))
        return code
    print(f"{finder.repo}#{number}: {finder.title}\n")
    notes = [r for r in rows if r["level"] == NOTE]
    for row in [r for r in rows if r["level"] != NOTE] + notes[:5]:
        print(f"{row['level']}  {row['text']}\n      {row['url']}")
    if len(notes) > 5:
        print(f"      and {len(notes) - 5} weaker matches (use --json to see them)")
    print(f"\nResult: {text}")
    print("Searched: " + "; ".join(finder.searched))
    for item in finder.skipped:
        print(f"Not searched: {item}")
    print(gh.footer())
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    sys.exit(main())
