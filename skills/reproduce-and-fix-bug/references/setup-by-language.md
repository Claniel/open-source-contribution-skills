# Set up a project and run one test

First look at `CONTRIBUTING`, then at `.github/workflows/`, then at the files
below. What the CI runs is what counts.

| You see | Install | All tests | One test |
|---------|---------|-----------|----------|
| `pyproject.toml`, `setup.py` | `python -m venv .venv && . .venv/bin/activate && pip install -e ".[test]"` (the extra may be called `dev` or `tests`, or be a dependency group: `pip install --group dev`) | `python -m pytest` | `python -m pytest tests/test_x.py::test_name` |
| `uv.lock` | `uv sync` | `uv run pytest` | `uv run pytest tests/test_x.py::test_name` |
| `tox.ini`, `noxfile.py` | `pip install tox` or `nox` | `tox -e py313`, `nox -s tests` | `tox -e py313 -- tests/test_x.py` when the project passes arguments on |
| `package-lock.json` | `npm ci` | `npm test` | `npm test -- path/to/x.test.js` |
| `pnpm-lock.yaml` | `corepack enable && pnpm install --frozen-lockfile` | `pnpm test` | `pnpm vitest run path/to/x.test.ts` or `pnpm jest path/to/x.test.ts` |
| `yarn.lock` | `corepack enable && yarn install --immutable` (old yarn: `--frozen-lockfile`) | `yarn test` | `yarn test path/to/x.test.js` |
| `Cargo.toml` | none | `cargo test` | `cargo test test_name` |
| `go.mod` | none | `go test ./...` | `go test ./pkg -run '^TestName$' -v` |
| `pom.xml` | none | `./mvnw test` or `mvn test` | `./mvnw test -Dtest=ClassName#method` |
| `build.gradle`, `build.gradle.kts` | none | `./gradlew test` | `./gradlew test --tests 'pkg.ClassName.method'` |
| `Gemfile` | `bundle install` | `bundle exec rspec` or `bundle exec rake test` | `bundle exec rspec spec/x_spec.rb:12` |
| `composer.json` | `composer install` | `vendor/bin/phpunit` | `vendor/bin/phpunit --filter testName` |
| `*.sln`, `*.csproj` | `dotnet restore` | `dotnet test` | `dotnet test --filter Name~TestName` |
| `CMakeLists.txt` | `cmake -B build && cmake --build build` | `ctest --test-dir build` | `ctest --test-dir build -R name` |

`corepack` is no longer part of Node 25 and newer. Install it with
`npm install -g corepack`, or install `pnpm` or `yarn` directly.

## In a container

For a project you do not know, without your home folder and tokens inside:

```bash
docker run --rm -it -v "$PWD":/src -w /src python:3.13 bash
```

If there is a `.devcontainer/` folder, the project has already described its own.

## When the setup fails

* Compare your language version with the one in the CI workflow.
* Read the first error, not the last one.
* If the documentation is wrong, that is a contribution too: a small pull request
  that fixes the setup guide is often very welcome.
