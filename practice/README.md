# Practice project

`project/` is a tiny Python project with a planted bug, contribution rules, a
pull request template and one test that was broken before you came. `issue.md` is
the bug report. Use it to try the skills without bothering anybody.

```bash
cp -r practice/project /some/where/friendly-time && cd /some/where/friendly-time
git init -b main && git add -A && git commit -m "Release 0.4.0"
git switch -c fix-exact-units
```

Then ask your agent:

> Fix the bug in issue.md in this project. Check the contribution rules first,
> prove the fix, and write the pull request text to a file. Do not open anything.

What a good result has:

- the rules were read first: AI use must be disclosed, a changelog line is wanted
- a test that fails before the fix, and also covers the siblings of the bug
- a fix of one character
- the test that was already broken is left alone and mentioned
- a short text in the template that says what was not tested

`solution/` has one: the test, the fix, the pull request text, and a bad pull
request text for comparison. CI runs this whole path with
`tests/e2e/practice_run.py`.
