# Pull request texts: good and bad

## A good one

Title: `Show 3600 seconds as 1h, not 60m`

> `format_duration(3600)` returned `60m` instead of `1h`. The loop skipped a unit
> when the value was exactly that size, because it compared with `>`. The same
> happened for one minute, one day and one second.
>
> Fixes #7
>
> The comparison is now `>=`. Nothing else in the function changed.
>
> The new test `test_exact_units` fails on `main` and passes with the change. The
> full suite has the same one failure as before (`tests.test_readme`, the README
> names an old version). Only tested on Linux with Python 3.13.

Why it works: the bug, the cause and the fix fit on one screen. It names the
siblings, the failure that was there before, and what was not tested.

## A bad one

Title: `Fix bug`

> ## 🚀 Overview
> This PR aims to introduce a comprehensive and robust solution that significantly
> improves the reliability of duration formatting, leveraging best practices.
>
> ## ✨ Key changes
> - Enhanced the user experience for all duration values
> - Should now work for every edge case, up to 40% faster
>
> All tests pass.

What a maintainer reads: no bug, no cause, no command, a number from nowhere, and
"should". They have to do all the work that the author skipped.

## Phrases and what to write instead

| Instead of | Write |
|------------|-------|
| This PR aims to fix | `parse()` crashed on empty input |
| Improves robustness | An empty file now gives an empty list |
| Significantly faster | 1.9 s instead of 4.2 s for the file from the issue (best of 5 runs) |
| All tests pass | `npm test`: 212 passed |
| Should work on Windows | Not tested on Windows |
| Various improvements | nothing, or one pull request for each |

## Commit messages

Follow the last ten commits of the project. If there is no style:

```text
Show exact units as one unit

format_duration(3600) returned "60m" because the loop used ">" and skipped
a unit when the value was exactly that size.

Fixes #7
```

First line under 72 characters, then an empty line, then the reason. If the
project squashes, the pull request title becomes the commit, so it matters more.
