import time
import unittest

import _paths  # noqa: F401
import github_api
import sync_shared
from fakes import Fake
from github_api import BudgetSpent, GitHub, GitHubError, NotFound, RateLimited, parse_ref


def client(answers, token="", budget=30):
    gh = GitHub(token=token, budget=budget)
    gh.transport = Fake(answers)
    return gh


class ParseRef(unittest.TestCase):
    def test_forms(self):
        for text, want in {
            "o/r": ("o", "r", None), "o/r#12": ("o", "r", 12), "https://github.com/o/r": ("o", "r", None), "https://github.com/o/r.git": ("o", "r", None),
            "https://github.com/o/r/issues/12": ("o", "r", 12), "https://github.com/o/r/pull/12/files#diff-1": ("o", "r", 12),
            "github.com/o/r.js/issues/3?x=1": ("o", "r.js", 3), "https://github.com/o/r/tree/main/src": ("o", "r", None),
        }.items():
            with self.subTest(text):
                self.assertEqual(parse_ref(text), want)

    def test_bad(self):
        for text in ("", "o", "../..", "https://example.com/o/r", "o r/x", "o/.."):
            with self.subTest(text), self.assertRaises(GitHubError):
                parse_ref(text)


class Limits(unittest.TestCase):
    def test_primary_limit_says_when_it_resets(self):
        gh = client({"/x": (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(int(time.time()) + 600)}, b"{}")})
        with self.assertRaisesRegex(RateLimited, r"resets in 1\d minutes.*GITHUB_TOKEN"):
            gh.get("/x")
        self.assertEqual(gh.calls, 1)      # no retry

    def test_secondary_limit(self):
        with self.assertRaisesRegex(RateLimited, "wait 60 seconds"):
            client({"/x": (429, {"retry-after": "60"}, b"{}")}).get("/x")
        with self.assertRaisesRegex(RateLimited, "secondary"):
            client({"/x": (403, {}, b'{"message": "You have exceeded a secondary rate limit"}')}).get("/x")

    def test_budget(self):
        gh = client({"/": {}}, budget=2)
        gh.get("/a")
        gh.get("/b")
        gh.get("/a")                       # from the cache
        with self.assertRaises(BudgetSpent):
            gh.get("/c")

    def test_other_errors(self):
        with self.assertRaises(NotFound):
            client({}).get("/x")
        with self.assertRaisesRegex(GitHubError, "rejected the token"):
            client({"/x": (401, {}, b"{}")}).get("/x")
        with self.assertRaisesRegex(GitHubError, "422"):
            client({"/x": (422, {}, b'{"message": "Validation Failed"}')}).get("/x")


class Token(unittest.TestCase):
    def test_goes_to_the_api_only(self):
        gh = client({"/x": {}, "raw.githubusercontent.com": "text"}, token="secret")
        gh.get("/x")
        gh.raw("o", "r", "HEAD", "a b.md")
        api, raw = gh.transport.requests
        self.assertEqual(api[2]["Authorization"], "Bearer secret")
        self.assertNotIn("Authorization", raw[2])
        self.assertTrue(raw[1].endswith("/a%20b.md"))

    def test_redirect_to_another_host_is_not_followed(self):
        gh = client({"/x": (301, {"location": "https://evil.example/x"}, b"{}")}, token="secret")
        with self.assertRaises(GitHubError):
            gh.get("/x")
        self.assertEqual(len(gh.transport.requests), 1)

    def test_renamed_repository(self):
        gh = client({"/repos/o/old": (301, {"location": github_api.API + "/repositories/1"}, b"{}"), "/repositories/1": {"full_name": "o/new"}})
        self.assertEqual(gh.get("/repos/o/old")["full_name"], "o/new")


class Pages(unittest.TestCase):
    def test_first_and_last(self):
        base = github_api.API + "/x"
        link = {"link": f'<{base}?page=2>; rel="next", <{base}?page=9>; rel="last"'}
        gh = client({"/x?per_page=100": (200, link, b"[1]"), "page=9": [9]})
        self.assertEqual(gh.get_first_and_last("/x"), ([1, 9], True))


class Shared(unittest.TestCase):
    def test_copies_are_up_to_date(self):
        self.assertEqual(sync_shared.out_of_date(), [])


if __name__ == "__main__":
    unittest.main()
