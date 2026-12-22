# Wording for review replies

Short, friendly, specific. No "Great catch!", no apologies in every message, no
long explanations nobody asked for.

| Situation | Reply |
|-----------|-------|
| Change done | Done in `3f2a91c`. I also added the empty string to the test. |
| Small disagreement | I kept `None` here because `load()` returns it for a missing file, and `test_missing` checks that. Happy to change it if you prefer an error. |
| Not clear | Do you mean the check in `parse()` or the one in `load()`? |
| Bigger request | That makes sense. It touches the writer too, so I would do it in a second pull request after this one. Is that fine? |
| Reviewer found a real mistake | You are right, that breaks for negative values. Fixed, and there is a test for it now. |
| CI fails for another reason | `docs` fails on `main` too (same error since yesterday), I left it alone. |
| Quiet for some weeks | Is there anything I can do to make this easier to review? |
| Declined | Thanks for looking at it and for the explanation. I will close this. |
| No time any more | I cannot finish this in the next weeks. If somebody wants to take over, please do, the branch can stay. |
| Asked about AI help | Yes, I used a coding agent for the first version of the test. I checked the change and ran the suite myself. |

## Do not

* Answer with a wall of generated text. Reviewers notice, and stop.
* Mark a thread as resolved that the reviewer opened, unless the project does it that way.
* Say "fixed" before it is pushed and tested.
* Argue about taste. Follow the project.
* Bring in other people to put pressure on the maintainers.
