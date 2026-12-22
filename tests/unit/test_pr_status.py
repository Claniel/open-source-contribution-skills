import unittest

import _paths  # noqa: F401
import pr_status
from fakes import Fake, days_ago, run


def person(login, **kw):
    return dict({"login": login, "type": "User"}, **kw)


def world(**kw):
    pr = {"title": "Show one hour as 1h", "state": "open", "merged_at": None, "html_url": "https://github.com/o/r/pull/9", "user": person("author"), "draft": False,
          "head": {"sha": "abc"}, "base": {"ref": "main"}, "mergeable": True, "mergeable_state": "clean", "created_at": days_ago(5)}
    pr.update(kw.pop("pr", {}))
    answers = {"/pulls/9": pr, "/issues/9/comments": [], "/pulls/9/comments": [], "/pulls/9/reviews": [], "/commits/abc/check-runs": {"check_runs": [ok("tests")]},
               "/commits/abc/status": {"statuses": []}, "/search/issues": {"items": [], "total_count": 1}}
    answers.update(kw)
    return Fake(answers)


def ok(name, conclusion="success"):
    return {"name": name, "status": "completed", "conclusion": conclusion, "html_url": "https://github.com/o/r/runs/1"}


def note(ident, login, body, days, reply_to=None, **kw):
    return dict({"id": ident, "user": person(login), "body": body, "created_at": days_ago(days), "in_reply_to_id": reply_to, "path": "a.py", "position": 1,
                 "html_url": f"https://github.com/o/r/pull/9#{ident}", "author_association": "NONE"}, **kw)


class Status(unittest.TestCase):
    def check(self, want, *words, **kw):
        code, text = run(pr_status, world(**kw), "o/r#9")
        self.assertEqual(code, want, text)
        for word in words:
            self.assertIn(word, text)
        return text

    def test_waiting_for_the_maintainers(self):
        self.check(0, "waiting for the maintainers", "Do not ping")
        self.check(0, "One short, friendly question is fine", pr={"created_at": days_ago(40)})

    def test_review_comment_without_answer(self):
        thread = [note(1, "reviewer", "Why not `>=` here?", 3)]
        self.check(3, "no answer yet to @reviewer on a.py", **{"/pulls/9/comments": thread})
        thread.append(note(2, "author", "Done in abc", 2, reply_to=1))
        self.check(0, **{"/pulls/9/comments": thread})

    def test_changes_requested_until_approved(self):
        review = {"user": person("boss"), "state": "CHANGES_REQUESTED", "body": "Please add a test", "submitted_at": days_ago(4), "html_url": "https://github.com/o/r/pull/9#r1"}
        self.check(3, "@boss asked for changes 4 days ago: Please add a test", **{"/pulls/9/reviews": [review]})
        self.check(0, "approved by @boss", **{"/pulls/9/reviews": [review, dict(review, state="APPROVED")]})

    def test_question_in_the_conversation(self):
        talk = [note(1, "visitor", "Does this work on Windows?", 3), note(2, "ci[bot]", "Coverage?", 3, user={"login": "ci[bot]", "type": "Bot"})]
        text = self.check(3, "no answer yet to @visitor", **{"/issues/9/comments": talk})
        self.assertNotIn("ci[bot]", text)

    def test_quotes_are_left_out(self):
        self.assertEqual(pr_status.short("\r\n> Which one?\r\n\r\nOnly the first."), "Only the first.")
        self.assertEqual(pr_status.short("> quote"), "(no text, open the link)")

    def test_checks(self):
        self.check(3, "check failed: lint", **{"/commits/abc/check-runs": {"check_runs": [ok("lint", "failure")]}})
        self.check(3, "PERSON  license/cla is not done", **{"/commits/abc/status": {"statuses": [{"context": "license/cla", "state": "pending", "target_url": None}]}})
        self.check(0, "a maintainer often has to approve", **{"/commits/abc/check-runs": {"check_runs": []}})

    def test_conflict_and_too_many_open(self):
        self.check(3, "merge conflict with main", pr={"mergeable": False, "mergeable_state": "dirty"})
        self.check(0, "4 pull requests of @author are open here", **{"/search/issues": {"items": [], "total_count": 4}})

    def test_finished(self):
        self.check(2, "Say thanks", pr={"state": "closed", "merged_at": days_ago(1)})
        self.check(2, "Read the reason", pr={"state": "closed"})


if __name__ == "__main__":
    unittest.main()
