---
name: check-duplicate-work
description: Check whether somebody is already fixing a GitHub issue or has fixed it, so that nobody opens a duplicate pull request. Use before writing code for an issue and again right before opening the pull request, or when someone asks "is there already a PR for this?", "is this bug already fixed?", "is anyone working on this issue?". A script searches open and closed pull requests by issue number, by keywords and by the files the fix touches, plus recent commits and claims in the comments, because many pull requests never mention the issue number.
license: MIT
compatibility: Python 3.9+ (standard library only) and internet access to api.github.com. Works without a token with fewer results, uses GITHUB_TOKEN when set.
---

# Check for duplicate work

A second pull request for the same bug wastes the time of three people: the
person here, the other contributor and the maintainer who has to choose. Many
pull requests do not mention the issue number, so one search is not enough.

Check twice:

1. **Before writing code**, with the issue only.
2. **Right before opening the pull request**, with the files of the fix. Days
   have passed, and somebody else may have been faster.

## 1. Before you start

```bash
python3 scripts/check_duplicates.py OWNER/REPO#123
```

If you already know which file has the bug, add it. This is the search that
finds the pull requests nobody linked:

```bash
python3 scripts/check_duplicates.py OWNER/REPO#123 --files src/parser.py
```

## 2. Before you open the pull request

From the branch with the fix:

```bash
git fetch origin        # or upstream, the remote of the original project
python3 scripts/check_duplicates.py OWNER/REPO#123 --files-from-git origin/main
```

## 3. Read the answer

| Exit code | Result | What to do |
|-----------|--------|------------|
| 0 | nothing found | go on. "Not searched" lines say what was left out |
| 3 | `LOOK` items | open each one and read the diff. The same file is not yet the same bug |
| 2 | `STOP` items | somebody has it covered, or it is fixed. Do not open another pull request |

The script finds candidates by number, words and files. Whether two changes do
the same thing is something you have to read:

* **Open pull request for the same bug.** Leave it to them. Useful help: test
  their branch and report the result, or review it. If it has been quiet for
  months, ask there kindly if they are still on it before you do anything.
* **Closed without merging.** Read why. If the maintainers did not want the
  change, they do not want it from you either. If the author ran out of time,
  build on it and give credit.
* **Merged.** Check that the fix is in the version the reporter used. Often the
  best contribution is one comment: "fixed by #456, released in 2.5.0".
* **Commit that touches the same lines.** Update your checkout and try to
  reproduce the bug again. If it is gone, say so in the issue.
* **Somebody offered to work on it.** Under about two months ago: leave it.
  Older with nothing to show: ask in the issue, wait a few days.

## 4. When the words are bad

The keywords come from the title. If they are too common or too few, choose
your own: the function name, the error message, the option.

```bash
python3 scripts/check_duplicates.py OWNER/REPO#123 --words parse_duration overflow
```

Issues have duplicates too. More searches by hand, also for GitLab and
others: [references/manual-search.md](references/manual-search.md).

## Limits to be honest about

* Without a token the script reads the files of the 10 closest open pull
  requests. With `GITHUB_TOKEN` it reads up to 400. A token without any scopes
  is enough. It prints how many it read.
* Work that nobody pushed yet is invisible.
* Exit code 0 means "found nothing in what was searched", not "there is nothing".

## Next

`reproduce-and-fix-bug`, or `write-pull-request` when the fix is done.
