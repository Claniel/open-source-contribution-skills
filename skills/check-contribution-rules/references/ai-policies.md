# Reading AI policies

There is no standard wording. These are common ones, and what they ask for.

| The project writes | It means |
|--------------------|----------|
| "We do not accept code that has been generated in whole or part by AI" | Stop. |
| "All contributions must be human written" | Stop. The word AI may not even appear. |
| A checkbox "I did not use AI tools for this pull request" | Stop, unless it can be left open with an explanation and the text says so. Never tick it when it is not true. |
| "Fully AI generated contributions are not accepted" | The person has to do real work: understand, change, test. If the agent did all of it, that is a no. |
| "Do not submit AI generated code that you do not understand" | Allowed. The person has to be able to explain every line in review. |
| "AI use must be disclosed", `Assisted-by:` trailers, an "AI use" section in the template | Allowed with disclosure, in exactly that form. |
| "AI agents may not open pull requests" | The person opens it, reads it before that, and answers the review. |
| "Do not use AI for issues labelled good first issue" | Those issues are for people who learn. Pick another one. |
| "Do not use AI to write comments or descriptions" | The person writes the pull request text and the replies alone. Do not draft them. |
| Nothing | No rule. Do good work, and be honest when asked. |

A ban with exceptions ("except translations", "except for finding bugs") is a
ban for everything else.

## Where to look

`AI_POLICY.md`, `CONTRIBUTING.md` (also in `.github/` and `docs/`), the pull
request template, `AGENTS.md` and `CLAUDE.md`, the code of conduct, and the
`.github` repository of the organization, whose files count for all its
repositories that do not have their own. The script reads all of these. Some
projects keep the policy on their website only.

## Settings that say no without words

Repository owners can turn off pull requests or allow them only for
collaborators. The API shows this as `has_pull_requests` and
`pull_request_creation_policy`, and the script reports it as `STOP`. Owners can
also limit how many pull requests a person without write access has open at the
same time. That limit is not visible from outside, so keep to one or two.

GitHub's documentation:
[disabling pull requests](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/disabling-pull-requests),
[limit open pull requests](https://github.blog/changelog/2026-06-17-limit-open-pull-requests-for-users-without-write-access/).

## Why maintainers are strict

Writing a patch became cheap, reviewing it did not. Every pull request costs a
volunteer time, and one that nobody understood, tested or needed costs the most.
A rule that sounds harsh is usually the result of many of those. Respecting it
is part of contributing.
