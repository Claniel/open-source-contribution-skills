# What issue_scout.py looks at

The score starts at 50. Points only sort the list. The verdict comes from the
strongest reason: one open pull request makes an issue `TAKEN`, whatever its score is.

| Signal | Points | Verdict at least |
|--------|--------|------------------|
| the project is archived or only collaborators can open pull requests | 0 | SKIP |
| closed | -50 | SKIP |
| conversation locked | -30 | SKIP |
| label like `wontfix`, `duplicate`, `invalid`, `by design`, `upstream` | -40 | SKIP |
| assigned | -30 | TAKEN |
| open pull request linked in the same repository | -40 | TAKEN |
| "I would like to work on this" in the last 60 days (`--claim-days`) | -30 | TAKEN |
| the same, but older and nothing followed | -5 | ASK |
| merged pull request or commit mentions it | -20, -10 | ASK |
| an earlier pull request was closed without merging | 0 | ASK |
| label like `needs info`, `needs triage`, `needs design`, `blocked` | -20 | ASK |
| a feature or a question | -15 | ASK |
| does not say what should happen, and no maintainer confirmed it | -10 | ASK |
| maintainer: "works as intended", "duplicate of" | -40 | ASK |
| maintainer: "should be fixed in" | -30 | ASK |
| maintainer: "needs discussion", "breaking change" | -15 | ASK |
| label like `bug`, or the issue type Bug | +15 | |
| label like `confirmed`, `accepted`, `triaged` | +15 | |
| maintainer: "PRs welcome", "go ahead" | +15 | |
| maintainer can reproduce it | +10 | |
| label like `good first issue`, `help wanted` | +10 | |
| steps or a code example | +10, or -10 without | |
| error message or stack trace | +5 | |
| active in the last two months | +5 | |
| more than 20 comments | -10 | |
| quiet for more than a year | -10 | |

A maintainer is an account that GitHub marks as owner, member or collaborator
of the repository. Members who hide their membership look like outsiders.

## Limits

* Words can mislead. "I will open an issue upstream" is not a claim, and "this
  should be fixed" can mean "please fix this".
* Pull requests that do not mention the issue are invisible here. That is what
  the `check-duplicate-work` skill is for.
* `-linked:pr` in the search hides issues with a linked pull request, including
  old abandoned ones. Use the GitHub search page when you want to see those.

## Searching by hand

```text
https://github.com/issues?q=is:open is:issue no:assignee -linked:pr label:"good first issue" language:python
https://github.com/OWNER/REPO/issues?q=is:issue is:open no:assignee sort:updated-desc label:bug
```

GitHub also collects them at `https://github.com/OWNER/REPO/contribute`.
