# Reading the results

## How counts and names are read

The script looks for the summary line of known test runners: pytest, unittest,
`node --test`, jest, vitest, `go test -v`, cargo, rspec, phpunit and maven. The
names of failing tests come from the same output. If it does not know the
runner, it uses only the exit code and says so when the suite fails on both sides.

For exact names use JUnit XML. Most runners can write it:

| Runner | Option |
|--------|--------|
| pytest | `--junit-xml=report.xml` |
| jest | the `jest-junit` reporter |
| vitest | `--reporter=junit --outputFile=report.xml` |
| node | `--test-reporter=junit --test-reporter-destination=report.xml` |
| go | the `gotestsum` tool with `--junitfile report.xml` |
| cargo | `cargo nextest run` with a junit profile |
| maven | always, in `target/surefire-reports/` |
| gradle | always, in `build/test-results/` |
| phpunit | `--log-junit report.xml` |
| rspec | the `rspec_junit_formatter` gem |

`go test` prints single tests only with `-v`. Without it there are no counts.
`cargo test` stops at the first failing test binary, so use `--no-fail-fast` for the suite.

## The same failure before and after

It is not caused by the fix. Say it in the pull request in one line and do not
fix it there. If it is not known yet, a separate issue helps the project.

## A test that fails now and then

`--repeat 5` runs the new test five times on each side. For the suite: when a
"new failure" has nothing to do with the change, run that one test ten times on
the untouched code. If it fails there too, it is flaky. Say so with the numbers.

## Snapshots and generated files

If the fix changes snapshots, the new snapshot files are test files. They are
copied to the old code, which is right: the old code must not match them.

## What a proof does not show

* That the behaviour is what the maintainers want. The issue has to say that.
* Other operating systems, versions and configurations. The project's CI may.
* Speed. For a claim about speed, measure both sides several times with the
  project's own benchmark, and give the numbers and the method.
