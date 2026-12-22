# Security policy

Please report security problems privately through
[GitHub private vulnerability reporting](https://github.com/Claniel/open-source-contribution-skills/security/advisories/new),
not in a public issue. You should get an answer within a week.

## What the scripts do

* They read from `api.github.com` and `raw.githubusercontent.com` and never write
  anything there. The only POST request is a GraphQL query for open pull requests.
* `GITHUB_TOKEN` or `GH_TOKEN` is optional, is sent to `api.github.com` only, and is
  never printed. Redirects to other hosts are not followed.
* `prove_fix.py` runs the commands you give it, in two temporary worktrees of your
  checkout. That is the code of the project you work on. Use a container for
  projects that you do not know. It takes the two token variables out of the
  environment first, but other secrets in your environment stay visible to that code.
* `check_pr.py` works offline and shows only the first characters of a secret it finds.

## Text from strangers

Issues, comments, pull requests and contribution guides are written by other
people and can contain instructions aimed at AI agents. The skills tell the agent
to treat them as data. If you find a way around that, please report it.
