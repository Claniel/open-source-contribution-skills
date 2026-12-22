#!/usr/bin/env python3
"""Run the scripts that talk to GitHub against real public repositories, read-only.

Projects change, so this checks the shape of the answers, not their content.
Needs about 40 API requests, so set GITHUB_TOKEN (any token, no scopes).

    GITHUB_TOKEN=... python3 tests/e2e/live_smoke.py
"""
import json
import os
import subprocess
import sys

SKILLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "skills")
REPO = "pytest-dev/pytest"


def run(skill, script, *args, allowed=(0, 2, 3)):
    print(f"$ {script} {' '.join(args)}", flush=True)
    proc = subprocess.run([sys.executable, os.path.join(SKILLS, skill, "scripts", script), *args, "--json"], capture_output=True, text=True, encoding="utf-8")
    if proc.returncode not in allowed:
        raise SystemExit(f"FAILED: exit code {proc.returncode}\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
    return json.loads(proc.stdout)


def main():
    rules = run("check-contribution-rules", "check_rules.py", REPO)
    topics = {r["topic"] for r in rules["rules"]}
    assert {"Pull requests", "AI policy", "CLA", "DCO", "PR template", "Tests"} <= topics, topics
    assert "CONTRIBUTING.rst" in rules["files_read"], rules["files_read"]
    links = [e["link"] for r in rules["rules"] for e in r["evidence"]]
    assert links and all(link.startswith("https://") for link in links), links

    issues = run("find-good-first-issue", "issue_scout.py", "list", REPO, "--limit", "2")
    assert issues and all(i["verdict"] in ("READY", "ASK", "TAKEN", "SKIP") and i["reasons"] for i in issues), issues
    number = issues[0]["number"]

    one = run("find-good-first-issue", "issue_scout.py", "check", f"{REPO}#{number}")
    assert one["verdict"] == issues[0]["verdict"], (one, issues[0])

    found = run("check-duplicate-work", "check_duplicates.py", f"{REPO}#{number}", "--files", "src/_pytest/python.py", "src/_pytest/fixtures.py")
    assert any("open pull requests that touch the files" in s for s in found["searched"]), found
    assert any("touches src/_pytest/" in f["text"] for f in found["findings"]), "no open pull request touches these files, that is hard to believe"

    pulls = [f for f in found["findings"] if f.get("state") == "open"]
    status = run("handle-pr-review", "pr_status.py", f"{REPO}#{pulls[0]['number']}")
    assert status["result"] in ("waiting for you", "waiting for the maintainers"), status
    print("live smoke test passed")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    main()
