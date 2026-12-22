# A test that proves the bug

## Good signs

* It fails on the untouched code with the wrong value from the issue.
* It would fail again if somebody put the bug back.
* It tests what a user sees (input, output, error), not private details.
* It contains the reported case and one or two siblings (the limits, zero, empty, one more, one less).
* It is as fast and as quiet as its neighbours. No sleep, no network, no fixed port.

## Red for the wrong reason

| The output says | What it means |
|-----------------|---------------|
| `ImportError`, `Cannot find module`, `could not compile` | the test did not run |
| `collected 0 items`, `no tests to run` | the name or the path is wrong |
| `fixture not found`, `undefined method` for a helper | the test setup is wrong |
| an assertion with other values than in the issue | you found another bug, or misread this one |
| a timeout | may be the bug (a hang), may be a slow machine. Find out which |

## Green for the wrong reason

* The test passes without the fix too. It checks something that always worked.
* The assertion is never reached: a missing `await`, an early `return`, a swallowed exception.
* It mocks the part that is broken.
* The expected value was copied from the output of the new code without thinking about it.

Try it: undo the fix for a moment, keep the test, run it. It must be red. The
`prove-bug-fix` skill does this in a separate worktree, so nothing gets lost.

## When a test is not possible

Some bugs are hard to test: timing, a graphic card, a real device, another
operating system. Then say that in the pull request, and show a real run before
and after instead. Do not add a test that proves nothing just to have one.
