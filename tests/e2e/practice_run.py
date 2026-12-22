#!/usr/bin/env python3
"""The whole way on the practice project: rules, reproduce, test, fix, proof, pull request.

Makes a git repository from practice/project in a temporary folder and runs the
scripts on it like a contributor would. Also checks that the proof script says
no when it should: no fix, a test that does not show the bug, a test that
cannot run, a fix that breaks something else.

    python3 tests/e2e/practice_run.py [--show]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RULES = os.path.join(ROOT, "skills", "check-contribution-rules", "scripts", "check_rules.py")
PROVE = os.path.join(ROOT, "skills", "prove-bug-fix", "scripts", "prove_fix.py")
TEXT = os.path.join(ROOT, "skills", "write-pull-request", "scripts", "check_pr.py")
SOLUTION = os.path.join(ROOT, "practice", "solution")
PY = f'"{sys.executable}"'
SHOW = "--show" in sys.argv
os.environ.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")


def run(*args, cwd, want=None):
    proc = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if SHOW:
        print("$ " + " ".join(os.path.basename(str(a)) if os.path.isabs(str(a)) else str(a) for a in args) + "\n" + proc.stdout + proc.stderr)
    if want is not None and proc.returncode != want:
        raise SystemExit(f"FAILED: exit code {proc.returncode} instead of {want}: {args}\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout


def git(*args, cwd):
    return run("git", "-c", "user.name=Practice", "-c", "user.email=practice@example.com", "-c", "core.autocrlf=false", *args, cwd=cwd, want=0)


def step(text):
    print("ok  " + text, flush=True)


def prove(repo, want, *extra):
    out = run(sys.executable, PROVE, "--base", "main", "--test", f"{PY} -m unittest tests.test_format", "--suite", f"{PY} -m unittest", "--json", *extra, cwd=repo, want=want)
    return json.loads(out)


def edit(repo, path, old, new):
    with open(os.path.join(repo, path), encoding="utf-8") as fh:
        text = fh.read()
    assert old in text, (path, old)
    with open(os.path.join(repo, path), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace(old, new, 1))


def main():
    root = tempfile.mkdtemp(prefix="practice-")
    repo = os.path.join(root, "friendly-time")
    try:
        shutil.copytree(os.path.join(ROOT, "practice", "project"), repo, ignore=shutil.ignore_patterns("__pycache__"))
        git("init", "-q", "-b", "main", cwd=repo)
        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", "Release 0.4.0", cwd=repo)
        git("switch", "-q", "-c", "fix-exact-units", cwd=repo)

        rules = json.loads(run(sys.executable, RULES, "--path", repo, "--json", "--save-template", os.path.join(root, "template.md"), cwd=root, want=3))
        found = {r["topic"]: r for r in rules["rules"]}
        assert found["AI policy"]["verdict"] == "disclosure", found["AI policy"]
        assert found["Changelog"]["level"] == "MUST" and "python -m unittest" in found["Tests"]["text"]
        step("rules: disclosure, changelog entry, test command and template found")

        assert "3600 -> 60m" in run(sys.executable, "-m", "friendly_time", "3600", cwd=repo, want=0)
        step("reproduced: 3600 seconds is shown as 60m")

        git("apply", os.path.join(SOLUTION, "test.patch"), cwd=repo)
        ev = prove(repo, 2)
        assert any("still fails" in p for p in ev["problems"]) and any("only test files" in p for p in ev["problems"]), ev["problems"]
        step("test without a fix: not proven")

        git("apply", os.path.join(SOLUTION, "fix.patch"), cwd=repo)
        ev = prove(repo, 0, "--run", f"{PY} -m friendly_time 3600", "--repeat", "2")
        assert ev["old_failures"] and not ev["new_failures"] and "60m" in ev["run"]["before"]["output"] and "1h" in ev["run"]["after"]["output"], ev
        assert ev["test"]["before"]["counts"] == [5, 1, 0] and ev["test"]["after"]["counts"] == [6, 0, 0], ev["test"]
        assert root not in json.dumps(ev) and os.path.expanduser("~") not in ev["markdown"].replace(sys.executable, "")
        assert git("worktree", "list", cwd=repo).count("\n") == 1 and "fix-exact-units" in git("branch", "--show-current", cwd=repo)
        step("test and fix: proven, the old failure is told apart, no worktree left behind")

        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", "Show exact units as one unit\n\nformat_duration(3600) returned 60m instead of 1h.", cwd=repo)
        prove(repo, 0)
        run(sys.executable, TEXT, os.path.join(SOLUTION, "pull-request.md"), "--title", "Show 3600 seconds as 1h, not 60m", "--template", os.path.join(root, "template.md"),
            "--ai-policy", "disclosure", "--ai-used", "--range", "main..HEAD", cwd=repo, want=0)
        out = json.loads(run(sys.executable, TEXT, os.path.join(SOLUTION, "bad-pull-request.md"), "--title", "Fix bug", "--template", os.path.join(root, "template.md"),
                             "--ai-policy", "disclosure", "--range", "main..HEAD", "--dco", "--json", cwd=repo, want=2))
        fails = " ".join(f["text"] for f in out["findings"] if f["level"] == "FAIL")
        for word in ("is missing", "home folder", "AI use disclosed", "title does not say", "Signed-off-by"):
            assert word in fails, (word, fails)
        step("pull request text: the good one passes, the bad one is stopped")

        edit(repo, "tests/test_format.py", 'self.assertEqual(format_duration(3600), "1h")', 'self.assertEqual(format_duration(7200), "2h")')
        edit(repo, "tests/test_format.py", "[format_duration(n) for n in (1, 60, 86400)], [\"1s\", \"1m\", \"1d\"]", "format_duration(5), \"5s\"")
        assert any("passes without the fix" in p for p in prove(repo, 2)["problems"])
        step("a test that does not show the bug: not proven")

        edit(repo, "tests/test_format.py", "import unittest\n", "import unittest\nimport module_that_is_not_there\n")
        assert any("did not really run" in p for p in prove(repo, 2)["problems"])
        step("a test that cannot run: not proven")

        git("checkout", "-q", "--", ".", cwd=repo)
        edit(repo, "friendly_time/__init__.py", 'or "0s"', 'or "0 seconds"')
        edit(repo, "tests/test_format.py", 'self.assertEqual(format_duration(0), "0s")', "pass")
        with open(os.path.join(repo, "tests", "test_zero.py"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("import unittest\n\nfrom friendly_time import format_duration\n\n\nclass Zero(unittest.TestCase):\n    def test_zero(self):\n"
                     "        self.assertIn(format_duration(0), ('0s',))\n")
        ev = prove(repo, 2)
        assert ev["new_failures"], ev
        step("a fix that breaks another test: not proven")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("practice run finished")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    main()
