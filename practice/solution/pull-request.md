## What was wrong

`format_duration(3600)` returned `60m` instead of `1h`. The loop skipped a unit when the value was exactly that size, because it compared with `>`. The same happened for one minute (`60s`), one day (`24h`) and one second (`0s`).

Fixes #7

## What this changes

The comparison is now `>=`. Nothing else in the function changed.

## How it was tested

The new test `test_exact_units` fails on `main` and passes with the change.

| Check | Before | After |
| --- | --- | --- |
| `python -m unittest tests.test_format` | fails: 1 failed, 5 passed | passes: 6 passed |
| `python -m unittest` | fails: 1 failed, 5 passed | fails: 1 failed, 6 passed (the same one) |

`tests.test_readme` fails with and without this change: the README still names version 0.3.0. I left that alone.

Only tested on Linux with Python 3.13.

## AI use

A coding agent found the comparison and wrote the test. I read the change, ran the commands above and can explain it.

- [x] There is a test that fails without the change
- [x] `CHANGELOG.md` has an entry
