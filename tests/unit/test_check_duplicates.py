import json
import unittest

import _paths  # noqa: F401
import check_duplicates
from check_duplicates import keywords, mentions
from fakes import Fake, comment, issue, linked, pull, run

EMPTY = {"items": [], "total_count": 0}


def world(**kw):
    """Answers for issue o/r#7 where nothing is found, plus the given changes."""
    answers = {"/issues/7": issue(), "/issues/7/timeline": [], "/search/issues": EMPTY, "/repos/o/r/commits": [], "/repos/o/r/pulls?": []}
    answers.update(kw)
    return Fake(answers)


class Words(unittest.TestCase):
    def test_code_names_come_first(self):
        self.assertEqual(keywords("[BUG] `Text.from_ansi` leaves empty lines when input has CRLF line endings"), (["Text.from_ansi"], ["leaves", "empty", "input", "CRLF"]))
        self.assertEqual(keywords("split_text crashes for cell positions past the end of the text")[0], ["split_text"])

    def test_options(self):
        self.assertEqual(keywords("--no-color is ignored")[0], ["--no-color"])
        self.assertEqual(keywords("Out-of-range negative style start hangs Text slicing"), ([], ["range", "negative", "style", "hangs"]))

    def test_names_from_the_body_without_links(self):
        codes, _ = keywords("It crashes", "see https://github.com/o/r/issues/1 and `parse_line` in `x`")
        self.assertEqual(codes, ["parse_line"])


class Mentions(unittest.TestCase):
    def test_kinds(self):
        for text, want in {
            "Fixes #7": "closes", "resolves: #7": "closes", "Closes https://github.com/o/r/issues/7": "closes", "fix o/r#7": "closes", "see #7": "mentions",
            "GH-7": "mentions", "#70": "", "other/repo#7": "", "7 days": "", "[#7](https://github.com/psf/black/pull/7)": "", None: "",
        }.items():
            with self.subTest(text):
                self.assertEqual(mentions(text, 7, "o/r"), want)


class Find(unittest.TestCase):
    def test_nothing_found(self):
        code, text = run(check_duplicates, world(), "o/r#7")
        self.assertEqual(code, 0, text)
        self.assertIn("files: none given", text)

    def test_open_pull_request_that_fixes_it(self):
        code, text = run(check_duplicates, world(**{"/issues/7/timeline": [linked(pull(9, "Fix hours", body="Fixes #7"))]}), "o/r#7")
        self.assertEqual(code, 2)
        self.assertIn("STOP  open pull request #9", text)

    def test_other_repository_does_not_count(self):
        self.assertEqual(run(check_duplicates, world(**{"/issues/7/timeline": [linked(pull(9, "Fix", body="Fixes o/r#7"), "x/other")]}), "o/r#7")[0], 0)

    def test_pull_request_inside_a_fork_is_a_note(self):
        code, text = run(check_duplicates, world(**{"/issues/7/timeline": [linked(pull(1, "Fix"), "x/r")]}), "o/r#7")
        self.assertEqual(code, 0)
        self.assertIn("NOTE  open pull request inside a fork: x/r#1", text)

    def test_closed_attempt_and_claim(self):
        events = [linked(pull(9, "Fix hours", state="closed", body="Fixes #7")), comment("Can I work on this?", "newbie")]
        code, text = run(check_duplicates, world(**{"/issues/7/timeline": events}), "o/r#7")
        self.assertEqual(code, 3)
        self.assertIn("closed without merging, read why", text)
        self.assertIn("@newbie offered to work on it 5 days ago", text)

    def test_dependency_bot_is_ignored(self):
        bump = pull(9, "Bump black", body="changes: #7 fixed", user={"login": "dependabot[bot]", "type": "Bot"})
        self.assertEqual(run(check_duplicates, world(**{"/search/issues": {"items": [bump], "total_count": 1}}), "o/r#7")[0], 0)

    def test_same_file_without_a_mention_rest(self):
        pr = dict(pull(9, "Tidy up units"), head={"ref": "tidy"})
        answers = {"/repos/o/r/pulls?": [pr], "/repos/o/r/pulls/9/files": [{"filename": "src/duration.py"}]}
        code, text = run(check_duplicates, world(**answers), "o/r#7", "--files", "src/duration.py")
        self.assertEqual(code, 3)
        self.assertIn("#9: Tidy up units (touches src/duration.py)", text)

    def test_same_file_without_a_mention_graphql(self):
        node = {"number": 9, "title": "Show format_duration hours right", "body": "", "isDraft": True, "createdAt": "", "updatedAt": "2026-12-01T00:00:00Z",
                "url": "https://github.com/o/r/pull/9", "headRefName": "x", "author": None, "files": {"nodes": [{"path": "src/duration.py"}]}}
        page = {"data": {"repository": {"pullRequests": {"totalCount": 1, "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [node]}}}}
        fake = world(**{"/graphql": page})
        code, text = run(check_duplicates, fake, "o/r#7", "--files", "src/duration.py", token="t")
        self.assertEqual(code, 3, text)
        self.assertIn("draft pull request #9", text)
        body = json.loads(next(r[3] for r in fake.requests if r[0] == "POST"))
        self.assertTrue(body["query"].startswith("query("))       # never a mutation

    def test_commit_that_fixed_it(self):
        commit = {"sha": "a" * 40, "html_url": "https://github.com/o/r/commit/a", "commit": {"message": "Compare with >=\n\nFixes #7"}}
        self.assertEqual(run(check_duplicates, world(**{"/repos/o/r/commits": [commit]}), "o/r#7", "--files", "a.py")[0], 2)

    def test_closed_issue(self):
        self.assertEqual(run(check_duplicates, world(**{"/issues/7": issue(state="closed", state_reason="not_planned")}), "o/r#7")[0], 2)

    def test_cut_short_is_never_clear(self):
        limited = (403, {"x-ratelimit-remaining": "0"}, b"{}")
        code, text = run(check_duplicates, world(**{"/search/issues": limited}), "o/r#7")
        self.assertEqual(code, 3)
        self.assertIn("cut short", text)

    def test_wrong_input(self):
        self.assertEqual(run(check_duplicates, world(), "o/r")[0], 1)
        self.assertEqual(run(check_duplicates, world(**{"/issues/7": pull(7, "x")}), "o/r#7")[0], 1)


if __name__ == "__main__":
    unittest.main()
