# Searching by hand

Replace the parts in capitals. All of these work in the search box of the project.

## GitHub

```text
is:pr 123                                    the number, also inside comments
is:pr is:open parse_duration in:title,body   a function name
is:issue "invalid duration" sort:updated-desc   the same error in other issues
is:pr is:closed is:unmerged parse_duration   earlier attempts
```

Commits that touched one file since a date:

```bash
git log --oneline --since=2026-06-01 origin/main -- src/parser.py
git log --oneline -S'parse_duration' origin/main        # commits that add or remove this text
git log --oneline --grep='#123' origin/main
```

Is a commit in a release already?

```bash
git tag --contains COMMIT
```

Is the fix on another branch, for example `next` or `develop`?

```bash
git log --oneline --all --grep='#123'
```

With the GitHub CLI:

```bash
gh pr list -R OWNER/REPO --search "123" --state all
gh pr list -R OWNER/REPO --state open --limit 200 --json number,title,files \
  --jq '.[] | select(any(.files[]; .path == "src/parser.py")) | "#\(.number) \(.title)"'
```

## GitLab, Codeberg, Bugzilla, Jira

* GitLab shows related merge requests under the issue. `git log --grep` works as above.
* Codeberg and other Forgejo or Gitea sites: references are in the issue timeline.
* Bugzilla: look at the attachments and at "Assigned to". A patch may wait there or in a linked review tool.
* Jira: look at the status ("Patch available", "In progress"), the assignee and the linked pull requests.
