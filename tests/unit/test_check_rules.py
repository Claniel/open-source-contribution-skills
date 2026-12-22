import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest

import _paths
import check_rules
from fakes import Fake, run


def label(sentence, heading=""):
    return check_rules.classify_ai(sentence, heading)


class Policies(unittest.TestCase):
    def test_sentences_of_real_projects(self):
        with open(os.path.join(_paths.ROOT, "tests", "fixtures", "policies.json"), encoding="utf-8") as fh:
            rows = json.load(fh)["sentences"]
        self.assertGreater(len(rows), 30)
        for row in rows:
            with self.subTest(row["repo"]):
                self.assertEqual(label(check_rules._plain(row["quote"])), row["label"], row["quote"])

    def test_not_about_contributions(self):
        for text in ("This library lets an LLM call your functions.", "Do not use tabs.", "All commits must be signed."):
            with self.subTest(text):
                self.assertNotIn(label(text), ("forbids", "disclosure"))

    def test_human_written_text_only(self):
        self.assertEqual(label("Pull request descriptions must be written by a human."), "narrow")
        self.assertEqual(label("All contributions must be human written."), "forbids")

    def test_subject_in_the_heading(self):
        self.assertEqual(label("Such pull requests are not accepted.", "AI generated code"), "forbids")

    def test_a_missing_ban_is_not_a_ban(self):
        self.assertNotEqual(label("We do not have a rule against AI tools."), "forbids")

    def test_verdict(self):
        def verdict(*labels):
            return check_rules.ai_verdict([(x, {}) for x in labels])
        self.assertEqual(verdict("mentions", "forbids", "narrow"), "forbids")
        self.assertEqual(verdict("forbids", "allowed"), "mixed")
        self.assertEqual(verdict("allowed", "disclosure"), "disclosure")
        self.assertEqual(verdict(), "none")

    def test_linked_policy(self):
        text = "Read our [AI policy](https://example.com/ai-policy) and the [style guide](https://example.com/style)."
        self.assertEqual(check_rules.linked_policies(text), ["https://example.com/ai-policy"])


class Checkout(unittest.TestCase):
    """Rules read from a small local checkout."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com", "-c", "core.autocrlf=false", *args],
                       cwd=self.dir.name, check=True, capture_output=True)

    def rules(self, files, messages=("Start",)):
        for path, text in files.items():
            full = os.path.join(self.dir.name, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        self.git("add", "-A")
        for message in messages:
            self.git("commit", "-q", "--allow-empty", "-m", message)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_rules.main(["--path", self.dir.name, "--json"])
        return code, {r["topic"]: r for r in json.loads(out.getvalue())["rules"]}

    def test_nothing_written(self):
        code, rules = self.rules({"README.md": "# Tool\n"})
        self.assertEqual(code, 0)
        self.assertEqual(rules["AI policy"]["verdict"], "none")

    def test_ban(self):
        code, rules = self.rules({"CONTRIBUTING.md": "# Contributing\n\n## AI\n\nWe do not accept AI generated code.\n"})
        self.assertEqual(code, 2)
        self.assertEqual(rules["AI policy"]["evidence"][0]["link"], "CONTRIBUTING.md:5")

    def test_disclosure_question_in_the_template(self):
        code, rules = self.rules({".github/pull_request_template.md": "## What\n\n## AI\n\nWhich AI tools were involved?\n\n- [ ] I ran the tests\n"})
        self.assertEqual((code, rules["AI policy"]["verdict"]), (3, "disclosure"))
        self.assertIn("What, AI; 1 checkboxes", rules["PR template"]["text"])

    def test_sign_off_habit(self):
        code, rules = self.rules({"README.md": "x"}, ["Fix a\n\nSigned-off-by: Dev <dev@example.com>"] * 3)
        self.assertEqual((code, rules["DCO"]["level"]), (3, "MUST"))
        self.assertIn("3 of the last 3 commits", rules["DCO"]["text"])

    def test_cla(self):
        code, rules = self.rules({"CONTRIBUTING.md": "You have to sign our Contributor License Agreement before we can merge.\n"})
        self.assertEqual((code, rules["CLA"]["level"], rules["CLA"]["person"]), (3, "MUST", True))

    def test_habits(self):
        _, rules = self.rules({"CONTRIBUTING.md": "Please open an issue first for larger changes.\n\n```\nnpm test\n```\n", "CHANGELOG.md": "# Changes\n",
                               "package.json": '{"scripts": {"test": "x"}}'}, ["fix: a", "feat: b"])
        self.assertEqual((rules["Issue first"]["level"], rules["Issue first"]["text"]), ("NOTE", "asked for features and large changes"))
        self.assertIn("npm test", rules["Tests"]["text"])
        self.assertIn("2 of the last 2 commits", rules["Commit style"]["text"])

    def test_issue_first(self):
        _, rules = self.rules({"CONTRIBUTING.md": "Please open an issue before you submit a pull request.\n"})
        self.assertEqual(rules["Issue first"]["level"], "MUST")
        _, rules = self.rules({"CONTRIBUTING.md": "Open an issue before you start on a new feature. Bug fixes can go straight to a pull request.\n"})
        self.assertEqual(rules["Issue first"]["text"], "not needed for a bug fix, read the lines")
        self.assertIn("Bug fixes can go straight", rules["Issue first"]["evidence"][-1]["text"])

        _, rules = self.rules({"CONTRIBUTING.md": "Before opening a PR, open a ticket describing the issue or feature the PR will address.\n"})
        self.assertEqual(rules["Issue first"]["level"], "MUST")

    def test_sentences_that_are_not_an_issue_first_rule(self):
        for text, want in {"Before starting work on an issue, check whether an open pull request already addresses it.": False, "Before you submit an issue, please search the issue tracker.": False,
                           "You don't need to ask before working on an issue.": False, "Please check in with us before starting work on a feature.": True,
                           "Before you start, please comment on the issue.": True, "Wait until a maintainer has approved the issue.": True}.items():
            with self.subTest(text):
                self.assertEqual(bool(check_rules.TOPICS["issue"].search(text)), want)

    def test_guide_on_a_website(self):
        code, rules = self.rules({"CONTRIBUTING.md": "See the [contributing guide](https://example.org/dev/contributing/) and the [CLA](https://example.org/contributing/cla).\n"})
        self.assertEqual((code, rules["AI policy"]["verdict"]), (3, "linked"))
        self.assertEqual(rules["Full guide"]["evidence"][0]["link"], "https://example.org/dev/contributing/")

    def test_a_written_changelog_rule_beats_the_habit(self):
        _, rules = self.rules({"CHANGELOG.md": "x", "CONTRIBUTING.md": "Add a line to CHANGELOG.md for every fix.\n"}, ["Release 1.0"])
        self.assertEqual(rules["Changelog"]["level"], "MUST")
        self.assertIn("count more than the habit", rules["Changelog"]["text"])
        self.assertNotIn("do not touch it", rules["Changelog"]["text"])

    def test_changelog_fragments(self):
        _, rules = self.rules({"CHANGELOG.md": "x", "changelog.d/12.fixed.md": "x"})
        self.assertIn("one small file per change in changelog.d/", rules["Changelog"]["text"])


class Settings(unittest.TestCase):
    def test_repository_settings_that_say_no(self):
        base = {"full_name": "o/r", "html_url": "https://github.com/o/r", "default_branch": "main", "archived": False, "has_pull_requests": True}
        tree = {"sha": "a" * 40, "tree": [], "truncated": False}
        for change, word in (({"archived": True}, "archived"), ({"has_pull_requests": False}, "turned off"),
                             ({"pull_request_creation_policy": "collaborators_only"}, "only collaborators")):
            with self.subTest(word):
                fake = Fake({"/repos/o/r": dict(base, **change), "/repos/o/r/git/trees/": tree, "/repos/o/r/commits": [], "/repos/o/r/community/profile": {"files": {}}})
                code, text = run(check_rules, fake, "o/r")
                self.assertEqual(code, 2, text)
                self.assertIn(word, text)

    def test_wrong_name(self):
        self.assertEqual(run(check_rules, Fake({}), "o/r")[0], 1)


if __name__ == "__main__":
    unittest.main()
