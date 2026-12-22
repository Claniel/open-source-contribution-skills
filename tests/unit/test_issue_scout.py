import json
import unittest

import _paths  # noqa: F401
import issue_scout
from fakes import Fake, comment, days_ago, issue, linked, pull, run


def verdict(item=None, events=(), **kw):
    return issue_scout.judge(item or issue(**kw), list(events))["verdict"]


class Judge(unittest.TestCase):
    def test_ready(self):
        self.assertEqual(verdict(), "READY")

    def test_taken(self):
        self.assertEqual(verdict(assignees=[{"login": "x"}]), "TAKEN")
        self.assertEqual(verdict(events=[linked(pull(9, "Fix"))]), "TAKEN")
        for text in ("I'd like to work on this", "Can I take this?", "Please assign me", "I'm working on it", "PR incoming"):
            with self.subTest(text):
                self.assertEqual(verdict(events=[comment(text)]), "TAKEN")

    def test_not_a_claim(self):
        for text in ("Same here on Linux", "> I'd like to work on this\n\nDid you finish?", "I will wait for the release"):
            with self.subTest(text):
                self.assertEqual(verdict(events=[comment(text)]), "READY")

    def test_ask(self):
        self.assertEqual(verdict(events=[comment("Can I take this?", days=200)]), "ASK")
        self.assertEqual(verdict(events=[linked(pull(9, "Fix", state="closed"))]), "ASK")
        self.assertEqual(verdict(events=[linked(pull(9, "Fix", state="closed", merged=True))]), "ASK")
        self.assertEqual(verdict(labels=[{"name": "enhancement"}]), "ASK")
        self.assertEqual(verdict(labels=[{"name": "needs info"}]), "ASK")
        self.assertEqual(verdict(title="It is broken", body="It does not work", labels=[]), "ASK")
        self.assertEqual(verdict(events=[comment("This works as intended.", role="MEMBER")]), "ASK")
        self.assertEqual(verdict(events=[comment("Should be fixed in 2.1", role="OWNER")]), "ASK")

    def test_skip(self):
        for change in ({"state": "closed"}, {"locked": True}, {"labels": [{"name": "wontfix"}]}, {"labels": [{"name": "Duplicate"}]}):
            with self.subTest(str(change)):
                self.assertEqual(verdict(**change), "SKIP")

    def test_other_repository_and_bots_do_not_count(self):
        self.assertEqual(verdict(events=[linked(pull(9, "Fix"), "x/fork"), comment("assign me", login="helper[bot]")]), "READY")

    def test_maintainer_says_welcome(self):
        plain = issue_scout.judge(issue(), [])["score"]
        self.assertGreater(issue_scout.judge(issue(), [comment("PRs are very welcome!", role="MEMBER")])["score"], plain)


OPEN = {"full_name": "o/r", "archived": False, "has_pull_requests": True, "pull_request_creation_policy": "all"}


class Commands(unittest.TestCase):
    def test_check_exit_codes(self):
        self.assertEqual(run(issue_scout, Fake({"/repos/o/r": OPEN, "/repos/o/r/issues/7": issue(), "/repos/o/r/issues/7/timeline": []}), "check", "o/r#7")[0], 0)
        self.assertEqual(run(issue_scout, Fake({"/repos/o/r": OPEN, "/repos/o/r/issues/7": issue(assignees=[{"login": "x"}]), "/repos/o/r/issues/7/timeline": []}), "check", "o/r#7")[0], 2)
        self.assertEqual(run(issue_scout, Fake({}), "check", "o/r#7")[0], 1)

    def test_project_without_outside_pull_requests(self):
        closed = {"/repos/o/r": dict(OPEN, pull_request_creation_policy="collaborators_only"), "/repos/o/r/issues/7": issue(), "/repos/o/r/issues/7/timeline": []}
        code, text = run(issue_scout, Fake(closed), "check", "o/r#7")
        self.assertEqual((code, text.split()[0]), (2, "SKIP"))
        fake = Fake(closed)
        code, text = run(issue_scout, fake, "list", "o/r")
        self.assertEqual((code, len(fake.requests)), (2, 1))
        self.assertIn("STOP  o/r: only collaborators", text)

    def test_list_hides_taken_issues(self):
        items = [issue(1, "A crash"), issue(2, "B crash"), issue(3, "C", labels=[{"name": "invalid"}], updated_at=days_ago(1))]
        fake = Fake({"/repos/o/r": OPEN, "/search/issues": {"items": items, "total_count": 3}, "/repos/o/r/issues/1/timeline": [linked(pull(9, "Fix"))], "/repos/o/r/issues/2/timeline": []})
        code, text = run(issue_scout, fake, "list", "o/r", "--label", "bug", "--json")
        self.assertEqual(code, 0)
        self.assertEqual({r["number"]: r["verdict"] for r in json.loads(text)}, {1: "TAKEN", 2: "READY"})
        self.assertIn("label%3A%22bug%22", fake.requests[1][1])


if __name__ == "__main__":
    unittest.main()
