# Contributing

Fixes, better wording and new checks are welcome. Reports from maintainers are
the most useful: what do the pull requests you get have in common, good or bad?

## Rules

* One change per pull request. For something larger, open an issue first.
* **Verify it.** Facts about GitHub, tools and licenses need a link to the official
  documentation or a command with its output. No numbers that nobody measured.
* A script change needs a unit test that fails without it.
* AI help is fine here. Say so in the pull request, and be able to explain every line.

## Layout

```text
skills/<name>/SKILL.md         what the agent reads first (under 250 lines)
skills/<name>/references/      details, opened when needed
skills/<name>/scripts/         Python 3.9+, standard library only
tools/github_api.py            the shared GitHub client, copied into the skills
practice/                      a tiny project with a planted bug
tests/unit/                    unit tests, with recorded API answers in tests/fixtures/api/
tests/e2e/                     practice run, test runners, install, live smoke test
```

The folder name must equal `name:` in the frontmatter. The `description:` says
what the skill does and when to use it, in words that people type.

After a change in `tools/github_api.py` run `python3 tools/sync_shared.py`.

## Before you open a pull request

```bash
python3 tools/lint_skills.py
python3 -m unittest discover -s tests/unit
python3 tests/e2e/practice_run.py
```

## Recorded API answers

`python3 tools/record_fixtures.py NAME` records a script run against a public
project, read-only. It keeps only the fields that the scripts read and replaces
logins, names and email addresses. Look at the diff before you commit it.

## Style

* Plain English, short sentences. No em dashes or en dashes, the linter checks it.
* Scripts read, they never write to GitHub, and never print a token.
* No real people in examples.
