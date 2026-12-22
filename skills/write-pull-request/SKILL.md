---
name: write-pull-request
description: Write a bug fix pull request that maintainers are happy to review and merge, with a short plain title and description in the project's template, what was wrong, why, what changed, how it was tested and honestly what was not. Use when someone asks to write a PR description or title, to open or submit a pull request to an open source project, to check a PR before sending, or before running gh pr create. A checker script finds unfilled template sections, local paths, secrets, filler phrases, unproven claims, missing AI disclosure, missing DCO sign-off and noise in the diff.
license: MIT
compatibility: Python 3.9+ (standard library only), git for checking commits. Works offline.
---

# Write the pull request

The reader is a volunteer with ten minutes and many tabs. They want to know: is
this a real bug, is the fix right, can I trust the tests? Everything else is in
the way.

## 1. Before the text

These come first:

* `check-contribution-rules`: AI help is allowed here. If it is forbidden, stop.
* `check-duplicate-work`: run it again now, with the files of the fix.
* `prove-bug-fix`: the evidence table.
* The person has read the whole diff and can explain it. If they only asked for
  the text, write the draft, and say in your answer that their review is still open.
  The draft must not claim it.
* If one of these cannot be done, for example because there is no network, say so in your
  answer. Do not skip it silently.
* They have at most one other open pull request in this project. If there are
  more, finish those first.

## 2. Write it

Use the project's template, with its headings, in its order. No template: use
[assets/pull-request.md](assets/pull-request.md). Good and bad examples:
[references/examples.md](references/examples.md).

**Title:** what is different for the user, in the commit style of the project.
"Show 3600 seconds as 1h, not 60m". Not "Fix bug" and not "Fix #123". It is not part
of the text file, so give it to the person together with the file.

**What was wrong and why:** two or three sentences. The visible effect, then the
cause in the code. Link the issue with `Fixes #123`. GitHub closes it on merge
only when the pull request goes to the default branch.

**What changed:** one or two sentences. The diff shows the rest. Name what a
reviewer could trip over: a changed default, a case you left alone on purpose.

**How it was tested:** the commands and the evidence table. Then one honest line
about what was not tested: "Only tested on Linux with Python 3.13."

**AI use:** if the project asks for it, say which tool and what it did, in the
place it asks for. If it does not ask, an honest line is still welcome. Never
write that no AI was used when you, an agent, helped.

Rules for the words:

* Short and plain, like one developer to another. Most bug fixes need under 150 words.
* Only claims that you can show. Numbers only when they were measured, with the method.
* No praise of your own work ("robust", "comprehensive"), no summary of the
  summary, no emoji headings, no list of every changed file.
* Do not ping people with `@` unless the project asks for it.
* Checkboxes: tick only what is true. Leave the others open and say why.

If the project does not want AI written descriptions, the person writes the text
alone. You can still run the checker on it.

## 3. Check it

```bash
python3 scripts/check_pr.py pr.md --title "Show 3600 seconds as 1h, not 60m" \
    --template pr-template.md --ai-policy disclosure --ai-used \
    --range upstream/main..HEAD
```

* `--template` the file that `check_rules.py --save-template` wrote.
* `--ai-policy` what the project says: `none`, `allowed`, `disclosure`, `forbids`.
* `--ai-used` always, when an agent helped.
* `--range` also reads the commit messages and the added lines: secrets, home
  folders, leftovers such as `debugger`, whitespace noise, size.
* `--dco` when every commit needs `Signed-off-by`.

`FAIL` (exit code 2) must be fixed. `WARN` (exit code 3) is for judgment, there
can be good reasons. Fix the cause, do not reword around the checker. If it finds
a real secret, the secret has to be revoked, not only removed.

## 4. The person sends it

Show the final title, text and diff. Opening a pull request is public and under
the person's name, so they do it, or tell you clearly to do it now:

```bash
git push -u origin fix-short-name
gh pr create -R OWNER/REPO --base main --title "..." --body-file pr.md
```

If the project says that people, not agents, open pull requests, then the person
opens it in the browser. Leave "Allow edits by maintainers" on. Do not start a
CLA or DCO for them, see `check-contribution-rules`.

One pull request per bug. After this one, wait for the review before you send
the next one to the same project.

## Next

`handle-pr-review`.
