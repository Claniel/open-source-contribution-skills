#!/usr/bin/env python3
"""Run a test before and after a fix, in two separate worktrees, and compare.

    python3 prove_fix.py --base origin/main --test "python -m pytest tests/test_x.py -q"
    python3 prove_fix.py --base origin/main --test "npm test -- x.test.js" --link node_modules \\
        --suite "npm test" --run "node repro.js" --run-files repro.js --out evidence.md

"before" is the commit your branch started from, plus only the new test files.
"after" is your branch, with uncommitted changes. Your own checkout is never
touched. The fix counts as proven when the test fails before, passes after,
and the full suite has no failure that was not there before.

Prints a Markdown table for the pull request, with paths of your machine
removed. Exit codes: 0 proven, 2 not proven, 3 proven with something to look
at, 1 the check could not run.

This runs the project's own code. For a project you do not know, run it in a
container. Standard library only, needs git.
"""
import argparse
import getpass
import glob
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

TEST_FILE = re.compile(r"(?:^|/)(?:tests?|specs?|__tests__|testing|testdata|fixtures)/|(?:^|/)test_[^/]+$|[._-](?:test|spec)s?\.[^/]+$|"
                       r"(?:Test|Tests|Spec|IT)\.\w+$|(?:^|/)conftest\.py$")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\r(?!\n)")

# Signs that a test did not run at all. That is not the same as failing because of the bug.
# caches and installed packages that a project forgot to ignore: never part of a fix
JUNK = re.compile(r"(?:^|/)(?:__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|node_modules|\.venv)/|\.pyc$|(?:^|/)\.DS_Store$")
NOT_JUNK = [f":(exclude,glob)**/{name}" for name in ("__pycache__/**", ".pytest_cache/**", ".mypy_cache/**", ".ruff_cache/**", "node_modules/**", ".venv/**", "*.pyc", ".DS_Store")]
NOT_FOUND = (126, 127, 9009)       # exit codes of a shell that cannot run the command
TELLING = re.compile(r"^\s*(?:E  |FAIL|ERROR|---? FAIL|not ok|\u25cf|\u2715|\u00d7)|\bassert|\berror\b|\bexpected\b|\bpanicked\b|\breceived\b|\bactual\b|\bgot\b|\bwant\b|\w(?:Error|Exception)\b|!=", re.I)
NOT_RUN = [
    (re.compile(r"\b(?:ModuleNotFoundError|ImportError)\b|Cannot find (?:module|package)|ERR_MODULE_NOT_FOUND|LoadError\b|cannot load such file|"
                r"no required module provides|cannot find package|unresolved import"), "something could not be imported"),
    (re.compile(r"\b(?:SyntaxError|IndentationError)\b|\berror: could not compile\b|\bCOMPILATION ERROR\b|\[build failed\]|Failed to compile|"
                r"\berror TS\d+|error: cannot find symbol|syntax error"), "the code did not compile"),
    (re.compile(r"no tests ran|collected 0 items|No test files? found|No tests? found|Ran 0 tests|no test files|0 examples, 0 failures|"
                r"No tests were (?:executed|found)|no tests to run", re.I), "no test was found"),
    (re.compile(r"command not found|is not recognized as an internal|: not found$|No such file or directory", re.M), "the command or a file was not found"),
]

# (name, summary pattern, how to read it). The last match in the output wins.
COUNTERS = [
    ("pytest", re.compile(r"^=* ?((?:\d+ (?:failed|passed|errors?|skipped|xfailed|xpassed|deselected|warnings?|rerun|subtests passed)(?:, )?)+) in [\d.:]+", re.M),
     lambda m: _words(m.group(1))),
    ("cargo", re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored", re.M), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    ("jest", re.compile(r"^\s*Tests:\s+(.*\d+ total)", re.M), lambda m: _words(m.group(1))),
    ("vitest", re.compile(r"^\s*Tests\s+(.*?)\s*\(\d+\)", re.M), lambda m: _words(m.group(1))),
    ("maven", re.compile(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)(?!.*Time elapsed)"),
     lambda m: (int(m[1]) - int(m[2]) - int(m[3]) - int(m[4]), int(m[2]) + int(m[3]), int(m[4]))),
    ("rspec", re.compile(r"^(\d+) examples?, (\d+) failures?(?:, (\d+) pending)?", re.M),
     lambda m: (int(m[1]) - int(m[2]) - int(m[3] or 0), int(m[2]), int(m[3] or 0))),
    ("phpunit", re.compile(r"^Tests: (\d+), Assertions: \d+(.*)\.$", re.M), lambda m: _phpunit(m)),
    ("phpunit", re.compile(r"^OK \((\d+) tests?,", re.M), lambda m: (int(m[1]), 0, 0)),
]
FAILED_NAMES = [
    re.compile(r"^(?:FAILED|ERROR) (\S+(?:::\S+)+|\S+\.py)", re.M),                      # pytest
    re.compile(r"^(?:FAIL|ERROR): (\w+ \([\w.]+\))", re.M),                               # unittest
    re.compile(r"^\s*--- FAIL: (\S+)", re.M),                                             # go
    re.compile(r"^test (\S+(?: - .*)?) \.\.\. FAILED$", re.M),                            # cargo
    re.compile(r"^\s+\u25cf (.+)$", re.M),                                                # jest
    re.compile(r"^\s*(?:\u00d7|FAIL)\s+(\S+.*? > .+?)(?:\s+\d+ms)?$", re.M),              # vitest
    re.compile(r"^\s*not ok \d+ - (.+)$", re.M), re.compile(r"^\s*\u2716 (.+?) \([\d.]+m?s\)$", re.M),   # node --test
    re.compile(r"^rspec (\S+) #", re.M),                                                  # rspec
    re.compile(r"^\d+\) (\S+::\S+)", re.M),                                               # phpunit
    re.compile(r"^\[ERROR\]\s+([\w.$]+[.:]\w+:\d+)", re.M),                               # maven
]


def _words(text):
    n = {}
    for count, word in re.findall(r"(\d+) (\w+)", text):
        n[word.rstrip("s") if word.startswith("error") else word] = int(count)
    return (n.get("passed", 0), n.get("failed", 0) + n.get("error", 0), n.get("skipped", 0) + n.get("xfailed", 0) + n.get("todo", 0))


def _phpunit(m):
    n = {k: int(v) for k, v in re.findall(r"(\w+): (\d+)", m.group(2))}
    bad = n.get("Failures", 0) + n.get("Errors", 0)
    return int(m.group(1)) - bad - n.get("Skipped", 0), bad, n.get("Skipped", 0)


def count_tests(output):
    """(passed, failed, skipped) from the summary of a known test runner, or None."""
    for name, rx, read in COUNTERS:
        found = list(rx.finditer(output))
        if not found:
            continue
        if name == "cargo":     # one summary per test binary
            return tuple(sum(x) for x in zip(*(read(m) for m in found)))
        return read(found[-1])
    m = re.search(r"^Ran (\d+) tests? in", output, re.M)      # unittest
    if m:
        tail = output[m.end():]
        n = {k: int(v) for k, v in re.findall(r"(failures|errors|skipped|expected failures)=(\d+)", tail)}
        bad = n.get("failures", 0) + n.get("errors", 0)
        skipped = n.get("skipped", 0) + n.get("expected failures", 0)
        return int(m.group(1)) - bad - skipped, bad, skipped
    node = dict(re.findall(r"^(?:#|\u2139) (pass|fail|skipped) (\d+)$", output, re.M))
    if "pass" in node:
        return int(node["pass"]), int(node.get("fail", 0)), int(node.get("skipped", 0))
    go = len(re.findall(r"^\s*--- PASS: ", output, re.M)), len(re.findall(r"^\s*--- FAIL: ", output, re.M)), len(re.findall(r"^\s*--- SKIP: ", output, re.M))
    return go if any(go) and re.search(r"^(?:ok|FAIL|PASS)\b", output, re.M) else None


def failed_names(output):
    names = set()
    for rx in FAILED_NAMES:
        names.update(re.sub(r"\s+", " ", n).strip() for n in rx.findall(output))
    return names


def read_junit(folder, pattern):
    """Exact results from JUnit XML files, which nearly every test runner can write."""
    passed = failed = skipped = 0
    names = set()
    for path in glob.glob(os.path.join(folder, pattern), recursive=True):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                failed += 1
                names.add(".".join(x for x in (case.get("classname"), case.get("name")) if x))
            elif case.find("skipped") is not None:
                skipped += 1
            else:
                passed += 1
    return ((passed, failed, skipped), names) if passed or failed or skipped else (None, set())


class Problem(Exception):
    pass


class Runner:
    def __init__(self, repo, timeout, keep=False):
        self.repo = self.git_in(repo, "rev-parse", "--show-toplevel").strip()
        self.timeout, self.keep = timeout, keep
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="prove-fix-"))
        self.trees = []

    @staticmethod
    def git_in(cwd, *args, env=None):
        proc = subprocess.run(["git", "-C", cwd, "-c", "core.quotepath=off", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=dict(os.environ, **env) if env else None)
        if proc.returncode != 0:
            raise Problem(f"git {args[0]}: {proc.stderr.strip()[:300]}")
        return proc.stdout

    def git(self, *args, env=None):
        return self.git_in(self.repo, *args, env=env)

    def snapshot(self):
        """The commit to test: HEAD, or HEAD plus uncommitted work as a loose commit that no branch points to."""
        head = self.git("rev-parse", "HEAD").strip()
        if not self.git("status", "--porcelain", "--", ".", *NOT_JUNK).strip():
            return head, False
        index = os.path.join(self.root, "index")
        shutil.copyfile(os.path.join(self.repo, self.git("rev-parse", "--git-path", "index").strip()), index)
        env = {"GIT_INDEX_FILE": index}
        self.git("add", "-A", "--", ".", *NOT_JUNK, env=env)
        tree = self.git("write-tree", env=env).strip()
        who = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in (("NAME", "prove-fix"), ("EMAIL", "prove-fix@localhost"))}
        return self.git("commit-tree", tree, "-p", head, "-m", "work in progress", env=who).strip(), True

    def worktree(self, name, commit, links):
        path = os.path.join(self.root, name)
        self.git("worktree", "add", "--detach", "--quiet", path, commit)
        self.trees.append(path)
        for link in links:
            source, target = os.path.join(self.repo, link), os.path.join(path, link)
            if os.path.exists(source) and not os.path.exists(target):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.symlink(source, target, target_is_directory=os.path.isdir(source))
        return path

    def run(self, command, cwd):
        """Run a shell command. Returns {code, output, seconds}."""
        env = dict(os.environ, NO_COLOR="1", FORCE_COLOR="0", TERM="dumb", PYTHONDONTWRITEBYTECODE="1")
        env.pop("GITHUB_TOKEN", None)      # the project's code does not need it
        env.pop("GH_TOKEN", None)
        start = time.monotonic()
        group = {"start_new_session": True} if os.name == "posix" else {}
        proc = subprocess.Popen(command, shell=True, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **group)
        try:
            data, _ = proc.communicate(timeout=self.timeout)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)      # the shell and its children
            data, _ = proc.communicate()
            code = "timeout"
        output = ANSI.sub("", data.decode("utf-8", "replace")).replace("\r\n", "\n")
        return {"code": code, "output": scrub(output, cwd, self.repo, self.root), "seconds": round(time.monotonic() - start, 1)}

    def close(self):
        if self.keep:
            print(f"kept: {self.root}", file=sys.stderr)
            return
        for path in self.trees:
            for link in (os.path.join(path, n) for n in os.listdir(path)) if os.path.isdir(path) else ():
                if os.path.islink(link):
                    os.unlink(link)      # never follow a link into the real checkout
            subprocess.run(["git", "-C", self.repo, "worktree", "remove", "--force", path], capture_output=True)
        shutil.rmtree(self.root, ignore_errors=True)
        subprocess.run(["git", "-C", self.repo, "worktree", "prune"], capture_output=True)


def scrub(text, *folders):
    """Remove what identifies this machine: folders, home, user and host name."""
    for folder in folders:
        for form in {folder, os.path.realpath(folder), folder.replace("\\", "/"), folder.replace("\\", "\\\\"), "/private" + folder}:
            text = text.replace(form + os.sep, "").replace(form + "/", "").replace(form, ".")
    home = os.path.expanduser("~")
    if len(home) > 3:
        text = text.replace(home, "~")
    for name in {socket.gethostname(), _user()}:
        if len(name) > 2 and name not in ("root", "runner", "user", "test", "admin", "build", "node"):
            text = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", "<name>", text)
    return text


def _user():
    try:
        return getpass.getuser()
    except Exception:
        return ""


def describe(result):
    if result["code"] == "timeout":
        return "timed out"
    word = "passes" if result["code"] == 0 else "fails"
    if result.get("counts"):
        passed, failed, skipped = result["counts"]
        parts = [f"{n} {label}" for n, label in ((failed, "failed"), (passed, "passed"), (skipped, "skipped")) if n]
        return f"{word}: {', '.join(parts) or 'no tests'}"
    return f"{word} (exit code {result['code']})"


def not_run_reason(result):
    """Why a failing test may have failed for another reason than the bug."""
    if result["code"] == "timeout":
        return ""
    counts = result.get("counts")
    for rx, reason in NOT_RUN:
        if rx.search(result["output"]) and not (counts and counts[1] and reason in ("the command or a file was not found", "no test was found")):
            return reason
    return ""


def test_run(runner, command, cwd, junit=None, repeat=1):
    results = []
    for _ in range(repeat):
        if junit:
            for old in glob.glob(os.path.join(cwd, junit), recursive=True):
                os.remove(old)
        res = runner.run(command, cwd)
        res["counts"], res["failed"] = count_tests(res["output"]), failed_names(res["output"])
        if junit:
            counts, names = read_junit(cwd, junit)
            if counts:
                res["counts"], res["failed"] = counts, names
        results.append(res)
    final = results[-1]
    final["codes"] = [r["code"] for r in results]
    return final


def excerpt(text, lines=12):
    """The part of a test log that says why it failed."""
    kept = [line.rstrip() for line in text.splitlines() if re.search(r"\w", line)]
    if len(kept) <= lines:
        return "\n".join(kept)
    hits = {i + k for i, line in enumerate(kept) if TELLING.search(line) for k in (0, 1)}
    chosen = sorted(i for i in hits if i < len(kept))[:lines] or range(len(kept) - lines, len(kept))
    return "\n".join([kept[i] for i in chosen] + ["..."])


def tail(text, lines):
    kept = [line.rstrip() for line in text.strip().splitlines()]
    return "\n".join(["..."] + kept[-lines:] if len(kept) > lines else kept)


def judge(ev):
    """Fill in ev['problems'], ev['notes'] and return the exit code."""
    before, after, problems, notes = ev["test"]["before"], ev["test"]["after"], [], []
    for part in ("test", "suite", "run"):
        for side in ("before", "after"):
            if part in ev and ev[part][side]["code"] in NOT_FOUND and not problems:
                problems.append(f"the --{part} command was not found: {ev[part]['command']}. On many systems python is called python3")
    if problems:       # everything else would only be a result of this
        ev["problems"], ev["notes"] = problems, notes
        return 2
    if before["code"] == 0:
        problems.append("the test passes without the fix, so it does not show the bug (or both sides import the code of your checkout, "
                        "for example after 'pip install -e')")
    elif not_run_reason(before):
        problems.append(f"the test did not really run before the fix: {not_run_reason(before)}. It has to fail because of the bug")
    if after["code"] != 0:
        problems.append("the test still fails with the fix")
    elif after["counts"] and after["counts"][0] == 0:
        problems.append("no test passed after the fix, the command may select nothing")
    for side, res in (("before", before), ("after", after)):
        if len({c == 0 for c in res["codes"]}) > 1:
            problems.append(f"the test is not stable {side} the fix (exit codes {', '.join(map(str, res['codes']))})")
    if not ev["source_files"]:
        problems.append("the branch changes only test files, there is no fix in it")
    if not ev["test_files"]:
        notes.append("no new or changed test file was found. A regression test belongs in the pull request")
    if ev["untracked"]:
        notes.append("new files that are not committed yet were included: " + ", ".join(ev["untracked"][:5]))
    suite = ev.get("suite")
    if suite:
        b, a = suite["before"], suite["after"]
        new = sorted(a["failed"] - b["failed"])
        ev["new_failures"], ev["old_failures"] = new, sorted(a["failed"] & b["failed"])
        if new:
            problems.append("new failures in the full suite: " + ", ".join(new[:5]))
        elif a["code"] != 0 and b["code"] == 0:
            problems.append("the full suite passed before and fails now")
        elif a["code"] != 0 and a["counts"] and b["counts"] and a["counts"][1] > b["counts"][1]:
            problems.append("more tests of the full suite fail than before")
        elif a["code"] != 0 and not (a["failed"] and b["failed"]):
            notes.append("the full suite fails before and after, and the names of the failing tests could not be read. Compare the logs, or use --junit")
        if a["counts"] and b["counts"] and sum(a["counts"]) < sum(b["counts"]):
            notes.append(f"the suite ran fewer tests than before ({sum(a['counts'])} instead of {sum(b['counts'])})")
    run = ev.get("run")
    if run and (run["before"]["code"], run["before"]["output"]) == (run["after"]["code"], run["after"]["output"]):
        notes.append("the real run gives the same output before and after")
    ev["problems"], ev["notes"] = problems, notes
    return 2 if problems else 3 if notes else 0


def one_line(text):
    """The output, when it is one short line that fits into the table."""
    text = text.strip()
    return text if text and "\n" not in text and "`" not in text and len(text) <= 60 else ""


def markdown(ev, lines):
    rows = [("New test: `" + ev["test"]["command"] + "`", describe(ev["test"]["before"]), describe(ev["test"]["after"]))]
    if ev.get("suite"):
        old = ev.get("old_failures") or []
        extra = f" (the same {len(old)} as before)" if old and not ev["new_failures"] else ""
        rows.append(("Full suite: `" + ev["suite"]["command"] + "`", describe(ev["suite"]["before"]), describe(ev["suite"]["after"]) + extra))
    if ev.get("run"):
        sides = [ev["run"][side] for side in ("before", "after")]
        short = [one_line(res["output"]) for res in sides]
        if all(short) and sides[0]["code"] == sides[1]["code"]:
            cells = [f"`{line}`" for line in short]
        else:
            cells = [f"exit code {res['code']}" for res in sides]
            cells[1] += ", same output" if sides[0]["output"] == sides[1]["output"] else ", different output"
        rows.append(("Real run: `" + ev["run"]["command"] + "`", *cells))
    out = [f"| Check | Before (`{ev['base'][:10]}`) | After |", "| --- | --- | --- |"]
    out += ["| " + " | ".join(c.replace("|", "\\|") for c in row) + " |" for row in rows]
    if ev.get("run") and "`" not in cells[0]:
        for side in ("before", "after"):
            out += ["", f"Real run {side}:", "", "```text", tail(ev["run"][side]["output"], lines) or "(no output)", "```"]
    if ev.get("old_failures"):
        out += ["", "Tests that fail with and without this change: " + ", ".join(f"`{n}`" for n in ev["old_failures"][:10])]
    return "\n".join(out) + "\n"


def prove(args):
    runner = Runner(args.repo, args.timeout, args.keep)
    try:
        fix, dirty = runner.snapshot()
        base = runner.git("merge-base", args.base, fix).strip()
        helpers = [os.path.normpath(p).replace(os.sep, "/") for p in args.run_files]
        untracked = [p for p in runner.git("ls-files", "--others", "--exclude-standard").splitlines() if p not in helpers and not JUNK.search(p)]
        changed = [p for p in runner.git("diff", "--name-only", "--diff-filter=d", base, fix).splitlines() if p and p not in helpers]
        if not changed:
            raise Problem(f"no changes between {args.base} and your branch")
        tests = args.test_files or [p for p in changed if TEST_FILE.search(p)]
        missing = [p for p in tests if p not in changed]
        if missing:
            raise Problem("not changed on this branch: " + ", ".join(missing))
        everything = [p for p in runner.git("diff", "--name-only", base, fix).splitlines() if p and p not in helpers]
        ev = {"base": base, "uncommitted": dirty, "test_files": tests, "untracked": untracked, "source_files": [p for p in everything if p not in tests and not TEST_FILE.search(p)]}
        say(f"before: {base[:10]} plus the changed tests ({len(tests)} files)   after: your branch{' with uncommitted changes' if dirty else ''}")
        trees = {"before": runner.worktree("before", base, args.link), "after": runner.worktree("after", fix, args.link)}
        for name in helpers:
            for cwd in trees.values():
                target = os.path.join(cwd, name)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(os.path.join(runner.repo, name), target)
        for part in ("suite", "run", "test"):
            command = getattr(args, part)
            if command:
                ev[part] = {"command": command}
        for side, cwd in trees.items():
            if args.setup:
                say(f"{side}: setup")
                res = runner.run(args.setup, cwd)
                if res["code"] != 0:
                    raise Problem(f"--setup failed ({side}, exit code {res['code']}):\n{tail(res['output'], 15)}")
            if args.suite:           # the untouched code first, without the new test
                say(f"{side}: full suite")
                ev["suite"][side] = test_run(runner, args.suite, cwd, args.junit)
            if side == "before" and tests:
                runner.git_in(cwd, "checkout", fix, "--", *tests)
            if args.run:
                say(f"{side}: real run")
                ev["run"][side] = runner.run(args.run, cwd)
            say(f"{side}: test")
            ev["test"][side] = test_run(runner, args.test, cwd, args.junit, args.repeat)
        return ev
    finally:
        runner.close()


def say(text):
    print(text, file=sys.stderr, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run a test before and after a fix in separate worktrees and print an evidence table.")
    ap.add_argument("--test", required=True, help="command that runs only the new test")
    ap.add_argument("--base", required=True, help="branch the pull request goes to, for example origin/main")
    ap.add_argument("--suite", help="command that runs the full test suite")
    ap.add_argument("--run", help="command that shows the bug in the real program (a reproduction script)")
    ap.add_argument("--run-files", nargs="+", default=[], metavar="PATH", help="files that --run needs and that are not part of the fix, for example repro.py")
    ap.add_argument("--setup", help="command to run once in each worktree first, for example 'npm ci'")
    ap.add_argument("--link", action="append", default=[], metavar="PATH", help="link this ignored folder from your checkout, for example node_modules")
    ap.add_argument("--test-files", nargs="+", metavar="PATH", help="test files to copy to the old code (default: found by name)")
    ap.add_argument("--junit", metavar="GLOB", help="read results from JUnit XML files, for example 'build/**/TEST-*.xml'")
    ap.add_argument("--repeat", type=int, default=1, help="run the new test this many times to catch flaky results")
    ap.add_argument("--timeout", type=int, default=900, help="seconds per command (default 900)")
    ap.add_argument("--lines", type=int, default=12, help="lines of the real run to keep (default 12)")
    ap.add_argument("--repo", default=".", help="path of the checkout (default: here)")
    ap.add_argument("--out", metavar="FILE", help="write the Markdown evidence to FILE")
    ap.add_argument("--json", action="store_true", help="machine readable output")
    ap.add_argument("--keep", action="store_true", help="keep the two worktrees")
    args = ap.parse_args(argv)
    if args.repeat < 1:
        ap.error("--repeat must be at least 1")
    try:
        ev = prove(args)
    except (Problem, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    code = judge(ev)
    text = markdown(ev, args.lines)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    if args.json:
        print(json.dumps(dict(ev, exit_code=code, markdown=text), indent=2, default=sorted))
        return code
    print("\n" + text)
    for item in ev["problems"]:
        print(f"PROBLEM  {item}")
    for item in ev["notes"]:
        print(f"NOTE     {item}")
    if ev["test"]["before"]["code"] != 0 and not ev["problems"]:
        print("Why it failed before (check that this is the bug from the issue):")
        print("\n".join("  " + line for line in excerpt(ev["test"]["before"]["output"]).splitlines()))
        print()
    print({0: "Result: PROVEN. The test fails without the fix, passes with it, and nothing else broke." if ev.get("suite") else
              "Result: PROVEN for the new test. Add --suite to show that nothing else broke.",
           2: "Result: NOT PROVEN. See the problems above.", 3: "Result: PROVEN, with notes to look at first."}[code])
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    sys.exit(main())
