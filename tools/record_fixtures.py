#!/usr/bin/env python3
"""Record fresh API answers for the unit tests (read-only, public projects only).

    python3 tools/record_fixtures.py                      # all of them
    python3 tools/record_fixtures.py rules-click

Works without a token, but all recordings together need more than the 60
requests per hour that GitHub allows then. People are made anonymous before
anything is written, see tests/recorded.py. Review the diff before you commit.
"""
import contextlib
import io
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
import _paths  # noqa: E402,F401
import check_duplicates  # noqa: E402
import check_rules  # noqa: E402
import issue_scout  # noqa: E402
import pr_status  # noqa: E402
from recorded import Recorder  # noqa: E402

RUNS = {
    "rules-click": (check_rules, ["pallets/click"]),
    "rules-pytest": (check_rules, ["pytest-dev/pytest"]),
    "rules-jsoup": (check_rules, ["jhy/jsoup"]),
    "rules-containerd": (check_rules, ["containerd/containerd"]),
    "rules-elasticsearch-py": (check_rules, ["elastic/elasticsearch-py"]),
    "duplicates-rich-4245": (check_duplicates, ["Textualize/rich#4245", "--files", "rich/text.py"]),
    "duplicates-rich-4284": (check_duplicates, ["Textualize/rich#4284", "--files", "rich/cells.py"]),
    "scout-list-rich": (issue_scout, ["list", "Textualize/rich", "--limit", "2", "--anyway"]),
    "scout-check-rich-4245": (issue_scout, ["check", "Textualize/rich#4245"]),
    "scout-check-rich-4284": (issue_scout, ["check", "Textualize/rich#4284"]),
    "status-rich-3702": (pr_status, ["Textualize/rich#3702"]),
}


def main():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name in sys.argv[1:] or list(RUNS):
        module, argv = RUNS[name]
        original = module.GitHub.transport
        recorder = Recorder(original)
        module.GitHub.transport = staticmethod(recorder)
        text = io.StringIO()
        try:
            with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
                code = module.main(argv)
        finally:
            module.GitHub.transport = staticmethod(original)
        print(f"##### {name}: exit code {code}\n{text.getvalue()}")
        if code == 1:
            print("not saved")
            continue
        owner = next(a for a in argv if "/" in a).split("/")[0]
        recorder.save(name, argv, now, keep_logins=[owner])
    return 0


if __name__ == "__main__":
    sys.exit(main())
