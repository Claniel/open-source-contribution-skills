# Test fixtures

* `api/*.json`: answers of the public GitHub REST API to one script run each,
  recorded with `tools/record_fixtures.py` without a token. Cut down to the fields
  the scripts read. Some long texts are cut after 1500 characters. Logins are replaced by `person-1`, `person-2`, ..., email
  addresses by `somebody@example.com`, home folders by `/home/user`, long dashes by short ones. A few names of maintainers in the
  documents were removed by hand. The file name says which script and project.
* `policies.json`: single sentences from the contribution rules of public
  projects, each with the project and the file, and the meaning a person gave it.

The texts belong to their projects and stay under their licenses
(for example BSD-3-Clause for pallets/click and MIT for Textualize/rich). They are
short excerpts for testing only.
