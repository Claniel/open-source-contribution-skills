# Open Source Contribution Skills for Claude Code, Codex, Cursor and Gemini CLI

**Seven tested Agent Skills that take you from "I want to help an open source project" to a bug fix pull request the maintainers are happy to merge.**

[![CI](https://github.com/Claniel/open-source-contribution-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/Claniel/open-source-contribution-skills/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Claniel/open-source-contribution-skills)](https://github.com/Claniel/open-source-contribution-skills/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-6f42c1.svg)](LICENSE)
![Python 3.9+, no dependencies](https://img.shields.io/badge/python-3.9%2B%2C%20no%20dependencies-e4572e)

This is the opposite of a pull request spam machine. It helps you send **fewer
and better** pull requests: find a good first issue, read the project's AI
policy, CLA and DCO rules, see if somebody already has a fix, reproduce the bug,
prove that your fix works, and write a pull request that is quick to review.
When a project does not want AI help or outside pull requests, the skills say stop.

![Three scripts at work: the contribution rules of a project with the quoted AI policy, a duplicate pull request found before any code was written, and a table that shows the test failing before and passing after the fix](docs/demo.svg)

*Real output, shortened.*

## Install

**Claude Code** (plugin marketplace):

```
/plugin marketplace add Claniel/open-source-contribution-skills
/plugin install open-source-contribution@open-source-contribution-skills
```

**Any agent** with the [skills CLI](https://github.com/vercel-labs/skills) (Codex, Cursor, Gemini CLI, Antigravity CLI, Claude Code and many more):

```bash
npx skills add Claniel/open-source-contribution-skills
```

<details>
<summary><b>OpenAI Codex, Cursor, Gemini CLI, or by hand</b></summary>

```bash
npx skills add Claniel/open-source-contribution-skills -a codex -g      # Codex, all projects
npx skills add Claniel/open-source-contribution-skills -a cursor        # Cursor, this project
gemini skills install https://github.com/Claniel/open-source-contribution-skills.git --path skills
```

By hand, for any tool that reads `SKILL.md` folders:

```bash
git clone https://github.com/Claniel/open-source-contribution-skills.git
cp -r open-source-contribution-skills/skills/* ~/.agents/skills/        # or .claude/skills, .cursor/skills ...
```
</details>

The scripts need Python 3.9 or newer and nothing else. They only read from
GitHub, and they work without a token. With `GITHUB_TOKEN` set (no scopes
needed) the limits are higher and the duplicate search is more complete.

## The skills

| Skill | What it does | Try asking |
|-------|--------------|------------|
| [find-good-first-issue](skills/find-good-first-issue/SKILL.md) | Lists the best open bugs of a project and checks one issue: does the project take outside pull requests, is it assigned, claimed or already fixed, is it clear enough | "Find me a good first issue in OWNER/REPO" |
| [check-contribution-rules](skills/check-contribution-rules/SKILL.md) | Reads AI policy, CLA, DCO, template, issue first rules, branch, commit style, changelog habits and tests, with links to the exact lines | "Does this project accept AI generated pull requests?" |
| [check-duplicate-work](skills/check-duplicate-work/SKILL.md) | Searches pull requests by issue number, by keywords and by the files the fix touches, plus recent commits | "Is somebody already fixing issue 123?" |
| [reproduce-and-fix-bug](skills/reproduce-and-fix-bug/SKILL.md) | Reproduce first, a failing test, the real cause, then the smallest fix in the project's style | "Reproduce this issue and fix it" |
| [prove-bug-fix](skills/prove-bug-fix/SKILL.md) | Runs the new test on the old and the fixed code in separate worktrees, compares the full suite, prints an evidence table | "Does this test really fail without my fix?" |
| [write-pull-request](skills/write-pull-request/SKILL.md) | A short, honest text in the project's template, and a checker for empty sections, local paths, secrets, filler and noise in the diff | "Write the pull request for this branch" |
| [handle-pr-review](skills/handle-pr-review/SKILL.md) | Shows what a pull request waits for, helps to answer reviews, failing checks and a no | "The maintainer asked for changes, what now?" |

Each skill works on its own. Together they are one path, and each ends with a
pointer to the next one.

## What it will not do

* Help with a project that forbids AI contributions, or hide that AI helped.
* Sign a CLA or add a DCO sign-off for you. It explains them, you decide.
* Open pull requests in bulk. One or two open ones per project is the limit it works with.
* Post comments or open anything by itself. The scripts have no code that writes to GitHub, and the skills tell the agent to show you the text first.

## Example: is the fix proven?

The repository has a [practice project](practice/README.md) with a planted bug.
This is the proof script on its fix (the part with the reason of the failure is left out):

```text
$ python3 prove_fix.py --base main --suite "python3 -m unittest" \
    --run "python3 -m friendly_time 3600" \
    --test "python3 -m unittest tests.test_format.FormatDuration.test_exact_units"

| Check | Before (`7325db10a6`) | After |
| --- | --- | --- |
| New test: `python3 -m unittest tests.test_format.FormatDuration.test_exact_units` | fails: 1 failed | passes: 1 passed |
| Full suite: `python3 -m unittest` | fails: 1 failed, 5 passed | fails: 1 failed, 6 passed (the same 1 as before) |
| Real run: `python3 -m friendly_time 3600` | `3600 -> 60m` | `3600 -> 1h` |

Tests that fail with and without this change: `test_names_the_current_version (tests.test_readme.Readme)`

Result: PROVEN. The test fails without the fix, passes with it, and nothing else broke.
```

It says NOT PROVEN when the test passes without the fix, when it only failed
because of an import error, when the result changes between runs, or when
another test broke.

## What is tested

CI runs all of this on every change and once a week:

* **Practice run** on Linux, macOS and Windows: rules, reproduction, failing
  test, fix, proof and pull request text on the practice project. The proof has
  to say no for a missing fix, a test that shows nothing, a test that cannot
  run, and a fix that breaks something else.
* **Ten real test runners:** pytest, unittest, `node --test`, jest, vitest,
  `go test`, cargo, rspec, phpunit and maven, each with a planted bug and an
  unrelated failure that must not be blamed on the fix.
* **Unit tests** for every script with recorded answers of the GitHub API from
  public projects. People in the recordings are anonymous.
* **Live smoke test:** the scripts read a real public repository.
* **Install** with Claude Code, the skills CLI and Gemini CLI.

Not tested: how well each agent and model picks the right skill by itself, and
GitHub Enterprise Server. GitLab, Codeberg and others are not supported by the
scripts, only the advice applies there.

The scripts find and quote text, they do not understand it. A policy can be
worded in a way that they misread, so the skills tell the agent to open the
quoted lines and read them.

## FAQ

### How do I make my first open source contribution?

Pick a project that you use, find a small confirmed bug, and make sure that
nobody works on it. Read CONTRIBUTING, reproduce the bug, write a test that
fails, fix it with as few lines as possible, and explain it in a few plain
sentences. The skills walk through these steps in this order.

### Can I use AI for open source pull requests?

It depends on the project. Some forbid it, some want it disclosed, many say
nothing. Check first, disclose when asked, and only send what you understand
yourself. [check-contribution-rules](skills/check-contribution-rules/SKILL.md)
finds the rule for a project.

### What is the difference between a CLA and a DCO?

A CLA is an agreement that you sign with the project once. A DCO sign-off is a
line in every commit (`git commit -s`) that states you have the right to submit
the code. Both are your own decision. [More](skills/check-contribution-rules/references/cla-and-dco.md)

### How do I know if there is already a pull request for an issue?

Searching for the issue number is not enough, because many pull requests never
mention it. Search for keywords and for open pull requests that change the same
file too. [check-duplicate-work](skills/check-duplicate-work/SKILL.md) does all three.

### Why was my pull request closed or ignored?

Often one of these: it duplicates another one, nobody confirmed the issue, there
is no test, the diff is full of unrelated changes, the template is empty, or the
project does not accept outside pull requests at all. All of them can be checked
before you start.

### Is this useful for maintainers?

Yes. Link it in your CONTRIBUTING file for people who use coding agents, and
write down your AI policy: contributors and tools can only follow what is
written. There are templates in
[ai-contribution-policy](https://github.com/Claniel/ai-contribution-policy#for-maintainers-ai_policymd-templates-and-badges).

## Related projects

- [ai-contribution-policy](https://github.com/Claniel/ai-contribution-policy):
  a deeper reading of AI policies, an index of popular repositories, and a hook
  that blocks `gh pr create` where AI is forbidden.
- [fixhunt](https://github.com/Claniel/fixhunt): searches many projects and
  trackers (GitHub, GitLab, Codeberg, Bugzilla, Jira, Launchpad) for bugs that are ready to fix.

Both are optional, the skills work without them.

## Contributing

Corrections are welcome, especially from maintainers: tell us what the pull
requests you get are missing. See [CONTRIBUTING.md](CONTRIBUTING.md).

If this saved you, or a maintainer, some time, a star helps others find it.

## License

[MIT](LICENSE)
