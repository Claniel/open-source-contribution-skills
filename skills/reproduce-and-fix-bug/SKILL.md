---
name: reproduce-and-fix-bug
description: Reproduce a bug from an issue in a project you do not maintain, write a failing test first, find the real cause and make the smallest fix in the style of the project. Use when someone says "fix this issue", "reproduce this bug", "write a regression test", or starts coding on somebody else's open source repository. Covers setting up the project, running unknown code safely, comparing with the untouched code, checking other callers and similar cases, and keeping the diff small.
license: MIT
compatibility: Needs git and whatever the project needs to build and run its tests. A container runtime is recommended for unknown projects.
---

# Reproduce first, then fix

A fix without a reproduction is a guess. The order is fixed: see the bug, write
a test that fails because of it, change the code, see the test pass.

## 1. Set up the untouched project

```bash
git clone https://github.com/YOU/REPO && cd REPO
git remote add upstream https://github.com/OWNER/REPO
git fetch upstream && git switch -c fix-short-name upstream/main
```

* Already have a checkout, or no fork? Make a branch from the up to date base
  (`git switch -c fix-short-name main`) and write `main` where these skills say `upstream/main`.
* Use the branch that the contribution rules name, not an old release.
* An unknown project runs its own code when you install it and when you test it.
  Prefer a container or a dev container, without your tokens and keys in it. Read
  scripts from an issue before you run them.
* Take the setup from CONTRIBUTING or from the CI workflow, which is the version
  that really works. Usual commands per language:
  [references/setup-by-language.md](references/setup-by-language.md).

**Run the full test suite once before changing anything** and keep the output.
Some tests may fail already. You have to know which.

## 2. Reproduce the bug

Use the steps from the issue, word by word, on the current default branch.
Then make them smaller: the least input that still shows it.

* It happens: write down the command and the exact output.
* It does not happen: try the reporter's version. If it is fixed since, say so in
  the issue with the version. That is a finished, useful contribution.
* It happens only sometimes: find out what makes it happen every time before you
  go on. A lucky pass proves nothing later.
* You cannot reproduce it: do not fix it anyway. Tell the person what you tried,
  and ask for the missing detail in the issue.

## 3. Write the test that fails

Put it next to the existing tests, in their style, with their helpers. Name it
after the behaviour, not after the issue number.

Run only this test and read the failure. It has to fail **because of the bug**:
the wrong value from the issue, or the same error. An import error, a typo or a
missing fixture is also red, and it proves nothing.
More on good and bad tests: [references/failing-tests.md](references/failing-tests.md).

## 4. Find the cause, not the place where it hurts

* Follow the wrong value back to where it is created. `git log -S'text'` and
  `git blame` show when and why a line came in. The reason is often in that
  commit or its pull request.
* Say the cause in one sentence before you edit: "The loop compares with `>`, so a
  value that is exactly one unit is skipped". If you cannot, keep looking.
* **Look for siblings.** Does the same mistake exist for other inputs or in
  similar functions? Bugs come in families. If 3600 seconds is wrong, try 60 and
  86400.
* **Check the callers.** `git grep` the function. Does anything rely on the
  current behaviour, a test for example? If an existing test expects it, the
  behaviour may be intended. Stop and ask in the issue.

## 5. Make the smallest change that fixes the cause

* Only lines that the fix needs. No reformatting, no renames, no new helpers "for
  later", no fixes for other things you noticed. Those can be their own issue.
* Write like the code around it: naming, error style, comment density, supported
  language versions. Turn off format on save if your editor changes other lines.
* No new dependency for a bug fix.
* A comment only where the reason is not obvious from the code.
* Changelog entry if the rules ask for it or contributors usually add one. The
  `check-contribution-rules` skill tells you.

Then run the new test, the full suite and the linter of the project. Compare the
failures with the ones from step 1.

## 6. Read your own diff

```bash
git diff upstream/main --stat
git diff upstream/main
```

Go through it line by line with the person. For every line: why is it needed? If
there is no answer, take it out. The person has to be able to explain the whole
change without you, because the maintainer will ask them.

Stop and talk to the person when the fix grows beyond a few files, changes
public behaviour, or needs a decision that belongs to the maintainers.

## Practice

The repository of these skills has a tiny project with a planted bug, an
issue and a solution in
[practice/](https://github.com/Claniel/open-source-contribution-skills/tree/main/practice).

## Next

`prove-bug-fix` for the evidence, then `write-pull-request`.
