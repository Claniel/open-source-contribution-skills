---
name: prove-bug-fix
description: Prove that a bug fix works. Runs the new test on the old code and on the fixed code in two separate git worktrees, compares the full test suite with the untouched code, runs the real program before and after, and prints a small evidence table for the pull request. Use when someone asks "does my fix really work?", "does this test fail without the fix?", "did I break anything?", "which tests were failing before?", or before opening a bug fix pull request. Works with pytest, unittest, node test, jest, vitest, go test, cargo test, rspec, phpunit, maven and any runner that writes JUnit XML.
license: MIT
compatibility: Python 3.9+ (standard library only), git, and the test tools of the project.
---

# Prove that the fix works

Maintainers cannot see what you ran. A small table with "fails before, passes
after, nothing else broke" answers their first three questions.

## 1. Run it

From the branch with the fix, best after a commit. Uncommitted changes are
included and new files are listed in a note. Your checkout is not touched,
everything happens in two temporary worktrees. Example for the
[practice project](https://github.com/Claniel/open-source-contribution-skills/tree/main/practice):

```bash
python3 scripts/prove_fix.py --base upstream/main \
    --test  "python3 -m unittest tests.test_format.FormatDuration.test_exact_units" \
    --suite "python3 -m unittest" \
    --run   "python3 -m friendly_time 3600" \
    --out   ../evidence.md
```

* `--base` the branch that the pull request goes to, `main` in a checkout without a fork.
* `--test` runs only the new test, for example `pytest tests/test_x.py::test_name`,
  `go test -run TestName ./pkg`, `npx jest test/x.test.js -t "name"`. A whole test
  file works too, but then the table counts its old tests as well. Changed test
  files are copied to the old code, the fix is not.
* `--suite` the full suite. On the old code it runs without the new test, so
  you see which failures were there before.
* `--run` shows the bug in the real program. A test alone can be wrong in the
  same way as the fix.

This runs the project's code. For a project you do not know, run all of it in a container.

Dependencies that live in the checkout are missing in a fresh worktree:

```bash
--link node_modules              # reuse the installed folder (npm, .venv, vendor)
--setup "npm ci"                 # or install again in each worktree
--run "python repro.py" --run-files repro.py      # a script that is not part of the fix
--junit "build/test-results/**/*.xml"             # exact results for any runner with JUnit XML
--repeat 5                       # is the new test stable?
```

A Python project that was installed with `pip install -e` imports the code of
your checkout, not of the worktree, and then both sides look fixed. Add
`--setup "pip install -e ."`, or put the source folder first:
`--test "PYTHONPATH=src python -m pytest tests/test_x.py"`. The same goes for
other tools that link to one fixed folder.

## 2. Read the result

| Exit code | Result | Meaning |
|-----------|--------|---------|
| 0 | PROVEN | fails before, passes after, no new failures |
| 2 | NOT PROVEN | the `PROBLEM` lines say why |
| 3 | PROVEN, with notes | read the `NOTE` lines before you use the table |
| 1 | could not run | wrong base, failed setup, no changes |

Problems and what they usually mean:

* **The test passes without the fix.** It does not show the bug. Go back to the
  test, not to the fix.
* **The test did not really run before the fix.** Import or compile error. If the
  test needs a new function from the fix, test the behaviour through something
  that exists in both versions.
* **New failures in the full suite.** The fix breaks something. Never change
  those tests to make them pass without understanding why they fail.
* **Not stable.** The result changes between runs. Find the reason first.

After PROVEN, still read "Why it failed before". Is that the bug from the issue?
More: [references/reading-results.md](references/reading-results.md).

## 3. Use the table

The script removes your folder names, home folder, user and host name from the
output. Read it once more yourself before it goes into the pull request, and
shorten the real run to the lines that matter.

```text
| Check | Before (`4fc89a6e8e`) | After |
| --- | --- | --- |
| New test: `python3 -m unittest tests.test_format.FormatDuration.test_exact_units` | fails: 1 failed | passes: 1 passed |
| Full suite: `python3 -m unittest` | fails: 1 failed, 5 passed | fails: 1 failed, 6 passed (the same 1 as before) |
| Real run: `python3 -m friendly_time 3600` | `3600 -> 60m` | `3600 -> 1h` |
```

You may leave out a row that does not help the reader. Never change a number, and
never write a table for something that did not run.
What was not tested (another system, another version, a real device) belongs
under it, in one line.

## By hand

The same with plain git, when the script does not fit:

```bash
git worktree add ../before "$(git merge-base upstream/main HEAD)"
git -C ../before checkout "$(git branch --show-current)" -- tests/test_format.py
(cd ../before && python3 -m unittest tests.test_format)     # must fail
python3 -m unittest tests.test_format                       # must pass
git worktree remove --force ../before
```

## Next

`check-duplicate-work` once more, then `write-pull-request`.
