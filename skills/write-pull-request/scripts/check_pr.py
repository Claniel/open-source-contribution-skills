#!/usr/bin/env python3
"""Check a pull request text, and the commits behind it, before anybody else reads them.

    python3 check_pr.py pr.md --title "Fix ..." --template pr-template.md
    python3 check_pr.py pr.md --ai-policy disclosure
    python3 check_pr.py --range origin/main..HEAD            # commit messages and added lines
    python3 check_pr.py pr.md --range origin/main..HEAD --dco

Text: template sections filled in, how it was tested and what was not, issue
link, paths and secrets of your machine, filler phrases, numbers without a
source, length. Commits: sign-off, secrets, whitespace noise, leftovers, size.

Works offline. Exit codes: 0 fine, 2 something must be fixed (FAIL), 3 only
things to look at (WARN), 1 the check could not run. Standard library only.
"""
import argparse
import json
import re
import subprocess
import sys

# ---------------------------------------------------------------------------
# Things that must not leave your machine
# ---------------------------------------------------------------------------
SECRETS = [
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("a GitLab token", re.compile(r"\bglpat-[\w-]{16,}")),
    ("an AWS key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("an API key", re.compile(r"\bsk-(?:[a-z]+-)*[A-Za-z0-9_-]{20,}|\bAIza[\w-]{30,}|\bnpm_[A-Za-z0-9]{30,}|\bpypi-[\w-]{40,}")),
    ("a Slack token", re.compile(r"\bxox[abprs]-[\w-]{10,}")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a signed token (JWT)", re.compile(r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}")),
    ("a password", re.compile(r"\b(?:password|passwd|secret|api[_-]?key|auth[_-]?token)\s*[=:]\s*['\"][^'\"\s]{8,}['\"]", re.I)),
]
GENERIC_USER = r"(?!(?:runner|user|username|you|me|yourname|name|example|vsts|circleci|\.\.\.|<|\$|\{)(?:[/\\]|\b))"
LOCAL = [
    ("a path in your home folder", re.compile(rf"(?<![\w.~/-])(?:/home/|/Users/|[A-Za-z]:\\+Users\\+|/mnt/[a-z]/Users/){GENERIC_USER}[\w.-]+|(?<![\w/])/root/[\w.-]+")),
    ("a shell prompt with user and host name", re.compile(r"(?m)^\s*[\w.-]+@[\w.-]+:[~/]\S*\s?[$#%]|\[\w[\w.-]*@[\w-]+ [^\]]+\][$#]")),
    ("a file:// link", re.compile(r"\bfile:///\S+")),
]
SOFT = [
    ("a temporary folder", re.compile(r"(?<![\w/])(?:/tmp/|/private/var/folders/|/var/folders/)[\w./-]+|\\AppData\\Local\\Temp\\")),
    ("a private network address", re.compile(r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b")),
    ("an internal host name", re.compile(r"\b[\w-]+\.(?:local|lan|internal|corp|intranet|localdomain)\b(?!\.\w)")),
    ("an email address", re.compile(r"\b[\w.+-]+@(?!(?:users\.noreply\.github\.com|noreply\.\w|example\.\w|[\w.-]*\.example\b))[\w-]+(?:\.[\w-]+)+")),
]

# ---------------------------------------------------------------------------
# Text that makes maintainers stop reading
# ---------------------------------------------------------------------------
FILLER = [(re.compile(rx, re.I), say) for rx, say in (
    (r"\bthis (?:pr|pull request|commit|change) (?:aims|seeks|is intended|is designed|introduces a comprehensive)\b", "start with what was wrong"),
    (r"\bi hope this (?:finds you|helps|message)\b", "drop it"),
    (r"\b(?:comprehensive(?:ly)?|robust(?:ly|ness)?|seamless(?:ly)?|holistic|meticulous(?:ly)?|cutting[- ]edge|state[- ]of[- ]the[- ]art|elegant(?:ly)?)\b", "say what it does instead"),
    (r"\b(?:leverag(?:e|es|ing)|utili[sz](?:e|es|ing)|facilitat(?:e|es|ing)|empower(?:s|ing)?|streamlin(?:e|es|ed|ing))\b", "use a plain verb"),
    (r"\b(?:it(?:'s| is) (?:worth noting|important to note)|needless to say|in conclusion|in summary|to summarize|overall,)", "drop it"),
    (r"\b(?:significantly|greatly|dramatically|vastly) (?:improv|enhanc|increas|reduc|boost)\w*", "give the measured number, or drop the word"),
    (r"\benhanc(?:e|es|ed|ing) (?:the )?(?:overall |user |developer |code )?(?:experience|quality|maintainability|readability|reliability|robustness)", "say what changed for the user"),
    (r"\b(?:production[- ]ready|battle[- ]tested|fully tested|thoroughly tested|enterprise[- ]grade|bulletproof)\b", "say which tests you ran"),
    (r"\b(?:best practices?|industry[- ]standard)\b", "name the rule or the reason"),
    (r"\bas an ai\b|\bcertainly[!,]|\bgreat question\b|\blet me know if you(?:'d| would) like\b", "chat text does not belong here"),
)]
GUESS = re.compile(r"\b(?:should (?:now )?(?:work|fix|be fixed|resolve|pass)|(?:probably|hopefully|presumably) (?:fix|work|resolve)\w*|i (?:think|believe) this (?:fix|work|resolve)\w*)\b", re.I)
NUMBER = re.compile(r"\b\d+(?:\.\d+)?\s?(?:%|x\b|\u00d7|times\b)\s*(?:\w+\s+){0,2}?(?:faster|slower|less|fewer|more|smaller|larger|better|improvement|reduction|speed\w*)", re.I)
TESTED = re.compile(r"\btest(?:ed|s|ing)?\b|\bverif(?:y|ied)\b|\breproduc\w+|\bchecked\b|\bbefore\b.*\bafter\b", re.I)
NOT_TESTED = re.compile(r"\b(?:not|never) (?:been )?(?:tested|tried|checked|run|verified|covered)\b|\buntested\b|\b(?:did|have|could|can)(?: not|n't|not) (?:\w+ )?(?:test|try|tried|tested|check|checked|run|verify|reproduce)\b|"
                        r"\bonly (?:tested|tried|ran|checked|run)\b|\btested only\b|\bno (?:access|way) to\b", re.I)
AI = re.compile(r"(?<![\w-])(?:AI|LLMs?|GenAI)(?![\w])|\b(?:claude|codex|copilot|chat ?gpt|gemini|cursor|coding (?:agent|assistant)|assisted-by|generated with|co-authored-by: .*(?:claude|copilot|cursor|codex|gemini))\b", re.I)
AI_DENIED = re.compile(r"\b(?:no|without(?: any)?|not (?:use|used|using)(?: any)?) (?:AI|LLMs?|generative)\b|\b(?:AI|LLMs?) (?:was|were|has|have) not\b|\bnot (?:written|generated|made|created) (?:with|by|using) (?:any )?(?:AI|an? LLM)\b", re.I)
NOTHING = re.compile(r"^\W*(?:none|no|nope|nothing|n/?a|not used|no ai|does not apply|not applicable)\W*$", re.I)
PLACEHOLDER = re.compile(r"#<[^>]+>|<issue[^>]*>|#(?:ISSUE|NNN+|XXX+|0000)\b|\bissue number\b|\[(?:describe|insert|add|your|link)[^\]]*\](?!\()|\b(?:TODO|TBD|FIXME)\b|\blorem ipsum\b", re.I)
_THING = r"(?:(?:a|the|some|small|minor|various|several) )*(?:bugs?|issues?|code|files?|stuff|things?|errors?|problems?|fix(?:es)?|readme(?:\.md)?|changes?|improvements?|#?\d+)"
VAGUE_TITLE = re.compile(rf"^(?:\w+(?:\([^)]*\))?!?: )?(?:(?:fix(?:ed|es)?|update[ds]?|bug ?fix(?:es)?|improve[ds]?|patch|minor|small|various)(?: {_THING})?|{_THING})\.?$", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
LEFTOVER = re.compile(r"^\s*(?:breakpoint\(\)|import pdb|pdb\.set_trace\(\)|debugger;?$|dbg!\(|console\.log\(|binding\.pry|var_dump\(|System\.out\.println\(\"(?:here|test|debug))|"
                      r"\b(?:describe|it|test)\.only\(|\b(?:TODO|FIXME|XXX):? (?:remove|delete|temporary)\b", re.I)
ODD_FILES = re.compile(r"(?:^|/)(?:\.DS_Store|Thumbs\.db|\.env(?:\.\w+)?|\.idea/|\.vscode/|node_modules/|__pycache__/|\.claude/|\.cursor/|\.codex/|\.gemini/)|\.(?:log|orig|rej|swp|pyc|tmp)$|"
                       r"(?:^|/)(?:evidence|pr|pr-template|pull-request|repro(?:duce)?|scratch|notes)\.\w+$", re.I)


class Checks:
    def __init__(self):
        self.rows = []

    def add(self, level, text, where=""):
        if not any(r["text"] == text and r["where"] == where for r in self.rows):
            self.rows.append({"level": level, "text": text, "where": where})


def mask(text):
    text = text.strip()
    return text[:6] + "..." if len(text) > 12 else text[:3] + "..."


def private_data(text, out, where, code=False):
    for kind, rx in SECRETS:
        for m in rx.finditer(text):
            out.add("FAIL", f"{kind} ({mask(m.group(0))}). Remove it, and revoke it if it was ever pushed", where)
    for kind, rx in LOCAL:
        for m in list(rx.finditer(text))[:3]:
            out.add("FAIL", f"{kind}: {m.group(0).strip()}", where)
    for kind, rx in [] if code else SOFT:
        for m in list(rx.finditer(text))[:3]:
            line = text[text.rfind("\n", 0, m.start()) + 1:].split("\n", 1)[0]
            if kind == "an email address" and re.match(r"\s*(?:signed-off|co-authored|reviewed|assisted|reported)-by:", line, re.I):
                continue
            out.add("WARN", f"{kind}: {m.group(0)}", where)


def norm(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def strip_comments(text):
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def sections(text):
    """[(heading, content)] of a Markdown text. Headings inside code blocks do not count."""
    out, fence = [("", [])], False
    for line in strip_comments(text).splitlines():
        if re.match(r"\s*(?:```|~~~)", line):
            fence = not fence
        m = None if fence else re.match(r"\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if m:
            out.append((m.group(1), []))
        else:
            out[-1][1].append(line)
    return [(h, "\n".join(c).strip()) for h, c in out]


def boxes(text):
    return [(m.group(1).lower() == "x", m.group(2).strip()) for m in re.finditer(r"^\s*[-*+]\s+\[([ xX])\]\s+(.+)$", strip_comments(text), re.M)]


def check_template(body, template, out):
    mine = {norm(h): c for h, c in sections(body) if h}
    parents = parent_headings(template)
    for heading, original in sections(template):
        key = norm(heading)
        if not key:
            continue
        if key not in mine:
            out.add("FAIL", f"the template section '{heading}' is missing. Keep it, and write 'does not apply' when that is true")
        elif not mine[key] and heading not in parents:
            out.add("FAIL", f"the section '{heading}' is empty")
        elif mine[key] and norm(mine[key]) == norm(original) and not boxes(original):
            out.add("FAIL", f"the section '{heading}' still has only the template text")
        elif boxes(mine[key]) and not without_boxes(mine[key]) and asks(template, heading):
            out.add("WARN", f"the section '{heading}' has only checkboxes, but the template asks something in a comment there")
    known = {norm(t) for _, t in boxes(body)}
    gone = [t for _, t in boxes(template) if norm(t) not in known]
    if gone:
        out.add("WARN", f"{len(gone)} checkboxes of the template are gone, for example: {gone[0][:80]}")


def without_boxes(text):
    return "\n".join(line for line in text.splitlines() if not re.match(r"\s*[-*+]\s+\[[ xX]\]", line)).strip()


def asks(template, heading):
    """Is there a comment with instructions right under this heading of the template?"""
    return bool(re.search(rf"^\s{{0,3}}#{{1,6}}\s+{re.escape(heading)}\s*#*\s*\n\s*<!--", template, re.M))


def ai_statement(body):
    """What the text says about AI help: 'yes', 'no' or ''. A heading alone says nothing."""
    ticked = " ".join(t for done, t in boxes(body) if done)
    found = [ticked] if AI.search(ticked) else []
    for heading, content in sections(body):
        content = without_boxes(content)
        if AI.search(heading):
            if NOTHING.match(content):
                return "no"
            found += [content] if content else []
        elif AI.search(content):
            found.append(content)
    if not found:
        return ""
    return "no" if AI_DENIED.search(" ".join(found)) else "yes"


def parent_headings(template):
    """Headings that are followed by a deeper heading. They may stay empty."""
    levels = [(len(m.group(1)), m.group(2)) for m in re.finditer(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", strip_comments(template), re.M)]
    return {text for (level, text), (following, _) in zip(levels, levels[1:]) if following > level}


def prose(body):
    """The text without code, tables, quotes, checkboxes and comments."""
    text = re.sub(r"(?s)(?:```|~~~).*?(?:```|~~~)", " ", strip_comments(body))
    return "\n".join(line for line in text.splitlines() if not re.match(r"\s*(?:\||>|[-*+]\s+\[[ xX]\])", line))


def check_body(body, out, template=None, ai_policy=None, ai_used=False, max_words=350):
    if not strip_comments(body).strip():
        out.add("FAIL", "the text is empty")
        return
    if template:
        check_template(body, template, out)
    private_data(body, out, "text")
    text = prose(body)
    m = PLACEHOLDER.search(text)
    if m:
        out.add("FAIL", f"a placeholder is left: {m.group(0)}")
    open_boxes = [t for done, t in boxes(body) if not done]
    if open_boxes:
        out.add("INFO", f"{len(open_boxes)} boxes are not ticked ({open_boxes[0][:60]}). Tick only what is true")

    plain = re.sub(r"`[^`]*`", " ", text)
    if not TESTED.search(body):
        out.add("FAIL", "it does not say how the change was tested")
    if not NOT_TESTED.search(text):
        out.add("WARN", "it does not say what was not tested. One honest line is enough, for example 'Not tested on Windows'")
    if re.search(r"\ball (?:existing |the )?tests? pass", text, re.I) and "`" not in body:
        out.add("WARN", "'all tests pass' without the command that you ran")
    if not re.search(r"(?:\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|refs?|related to|part of|see)\b:?\s+)?(?:#\d+|github\.com/\S+/issues/\d+|[A-Z]{2,}-\d+)", text, re.I):
        out.add("WARN", "no link to an issue ('Fixes #123')")
    for rx, say in FILLER:
        m = rx.search(plain)
        if m:
            out.add("WARN", f"filler: '{m.group(0).strip()}'. {say[0].upper() + say[1:]}")
    m = GUESS.search(plain)
    if m:
        out.add("WARN", f"a guess: '{m.group(0)}'. Say what you ran and what you saw")
    m = NUMBER.search(plain)
    if m:
        out.add("WARN", f"a number: '{' '.join(m.group(0).split())}'. Keep it only when you measured it, and say how")
    pings = sorted(set(re.findall(r"(?<![\w/`.])@([A-Za-z0-9][\w-]*(?:/[\w-]+)?)", plain)))
    if pings:
        out.add("WARN", "it notifies people: " + ", ".join("@" + p for p in pings[:5]) + ". Remove the @ unless they asked for it")
    if len(EMOJI.findall(text)) > 1:
        out.add("WARN", "decorative emoji. Plain headings are easier to read")
    count = len(re.findall(r"\b[\w'-]+\b", re.sub(r"(?m)^\s{0,3}#.*$", "", plain)))
    if count > max_words:
        out.add("WARN", f"{count} words of prose. Most bug fixes need fewer than {max_words}")

    says, denies = ai_statement(body), AI_DENIED.search(text)
    if ai_policy == "forbids":
        out.add("FAIL", "the project does not accept AI help. Do not open this pull request if AI helped with it")
    elif ai_policy == "disclosure" and says != "yes":
        out.add("FAIL", "the project wants AI use disclosed, and the text does not say it. Name the tool and what it did")
    if denies or says == "no":
        words = f"'{denies.group(0)}'" if denies else "no AI use"
        if ai_used:
            out.add("FAIL", f"the text says {words}. That is not true when an AI agent helped")
        elif ai_policy != "forbids":
            out.add("WARN", f"the text says {words}. This has to be true. Never say it when an agent helped")


def check_title(title, out):
    if VAGUE_TITLE.match(title.strip()):
        out.add("FAIL", "the title does not say what was fixed", "title")
    if len(title) > 72:
        out.add("WARN", f"the title has {len(title)} characters, keep it under 72", "title")
    if title.rstrip().endswith("."):
        out.add("WARN", "no full stop at the end of a title", "title")
    private_data(title, out, "title")


# ---------------------------------------------------------------------------
# Commits
# ---------------------------------------------------------------------------
def git(*args):
    proc = subprocess.run(["git", "-c", "core.quotepath=off", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"git {args[0]}: {proc.stderr.strip()[:200]}")
    return proc.stdout


def check_range(span, out, dco=False):
    base, _, head = span.partition("..")
    head = head.lstrip(".") or "HEAD"
    raw = git("log", "--no-merges", "--format=%h%x00%ae%x00%B%x01", f"{base}..{head}")
    commits = [c.strip("\n").split("\x00") for c in raw.split("\x01") if c.strip()]
    if not commits:
        raise RuntimeError(f"no commits in {span}")
    for sha, email, message in commits:
        where = f"commit {sha}"
        private_data(message, out, where)
        host = email.rsplit("@", 1)[-1]
        if "." not in host or re.search(r"\.(?:local|lan|localdomain|internal|home|corp)$", host):
            out.add("FAIL", "the author email ends in the name of your computer. Set user.email and amend the commit", where)
        subject = message.splitlines()[0] if message.strip() else ""
        if VAGUE_TITLE.match(subject):
            out.add("WARN", f"the message does not say what changed: '{subject}'", where)
        if re.match(r"(?:fixup|squash|amend)! |wip\b", subject, re.I):
            out.add("WARN", f"clean up before review: '{subject[:60]}'", where)
        if dco and f"<{email.lower()}>" not in "\n".join(re.findall(r"(?im)^signed-off-by: .*$", message)).lower():
            out.add("FAIL", "no Signed-off-by line that matches the author. The person signs off with: git commit --amend -s", where)

    point = git("merge-base", base, head).strip()
    path = ""
    for line in git("diff", "--unified=0", point, head).splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("+") and path:
            private_data(line[1:], out, path, code=True)
            if LEFTOVER.search(line[1:]):
                out.add("WARN", f"looks like a leftover: {line[1:].strip()[:70]}", path)

    def lines(*extra):
        rows = [r.split("\t") for r in git("diff", "--numstat", *extra, point, head).splitlines()]
        return {r[2]: int(r[0]) + int(r[1]) for r in rows if r[0] != "-"}

    full, real = lines(), lines("-w", "--ignore-blank-lines")
    noise = sum(full.values()) - sum(real.values())
    if noise > 10 and noise * 5 > sum(full.values()):
        out.add("WARN", f"{noise} of {sum(full.values())} changed lines are only whitespace. Undo the reformatting")
    odd = [p for p in full if ODD_FILES.search(p)]
    if odd:
        out.add("WARN", "files that do not look like part of a fix: " + ", ".join(odd[:5]))
    out.add("INFO", f"{len(commits)} commits, {len(full)} files, {sum(full.values())} changed lines")
    if len(full) > 10 or sum(full.values()) > 400:
        out.add("WARN", "large for a bug fix. Can a part of it be left out?")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a pull request text and its commits before you send them.")
    ap.add_argument("body", nargs="?", help="Markdown file with the pull request text, or - for standard input")
    ap.add_argument("--title", help="the pull request title")
    ap.add_argument("--template", metavar="FILE", help="the project's pull request template (check_rules.py --save-template writes it)")
    ap.add_argument("--ai-policy", choices=["none", "allowed", "disclosure", "forbids"], help="what the project says about AI help")
    ap.add_argument("--ai-used", action="store_true", help="an AI agent helped with this change")
    ap.add_argument("--range", metavar="BASE..HEAD", help="also check these commits, for example origin/main..HEAD")
    ap.add_argument("--dco", action="store_true", help="the project wants every commit signed off")
    ap.add_argument("--max-words", type=int, default=350, help="warn above this many words of prose (default 350)")
    ap.add_argument("--json", action="store_true", help="machine readable output")
    args = ap.parse_args(argv)
    if not (args.body or args.title or args.range):
        ap.error("give a text file, --title or --range")
    out = Checks()
    try:
        if args.body:
            body = sys.stdin.read() if args.body == "-" else open(args.body, encoding="utf-8").read()
            template = open(args.template, encoding="utf-8").read() if args.template else None
            check_body(body, out, template, args.ai_policy, args.ai_used, args.max_words)
        if args.title:
            check_title(args.title, out)
        if args.range:
            check_range(args.range, out, args.dco)
    except (OSError, UnicodeDecodeError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    levels = [r["level"] for r in out.rows]
    code = 2 if "FAIL" in levels else 3 if "WARN" in levels else 0
    if args.json:
        print(json.dumps({"exit_code": code, "findings": out.rows}, indent=2))
        return code
    for row in sorted(out.rows, key=lambda r: ("FAIL", "WARN", "INFO").index(r["level"])):
        print(f"{row['level']}  " + (f"{row['where']}: " if row["where"] and row["where"] != "text" else "") + row["text"])
    print(("\n" if out.rows else "") + {0: "Result: ready for a person to read it once more.",
                                       2: f"Result: {levels.count('FAIL')} to fix before anybody else sees this.",
                                       3: f"Result: nothing broken, {levels.count('WARN')} to look at."}[code])
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    sys.exit(main())
