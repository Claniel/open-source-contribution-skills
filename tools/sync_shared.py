#!/usr/bin/env python3
"""Copy tools/github_api.py into every skill that talks to GitHub.

Each skill folder has to work on its own, so the client is copied, not
imported from outside. Run this after changing the master copy. With --check
it only reports copies that differ (used by the linter and CI).
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, "tools", "github_api.py")
SKILLS = ("find-good-first-issue", "check-contribution-rules", "check-duplicate-work", "handle-pr-review")


def targets():
    return [os.path.join(ROOT, "skills", s, "scripts", "github_api.py") for s in SKILLS]


def out_of_date():
    with open(MASTER, "rb") as fh:
        want = fh.read()
    stale = []
    for path in targets():
        try:
            with open(path, "rb") as fh:
                same = fh.read() == want
        except OSError:
            same = False
        if not same:
            stale.append(os.path.relpath(path, ROOT))
    return stale


def main():
    stale = out_of_date()
    if "--check" in sys.argv[1:]:
        for path in stale:
            print(f"out of date: {path} (run python3 tools/sync_shared.py)")
        return 1 if stale else 0
    for path in targets():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(MASTER, path)
    print(f"{len(stale)} copies updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
