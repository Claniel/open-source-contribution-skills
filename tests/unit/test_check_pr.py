import contextlib
import io
import os
import subprocess
import tempfile
import unittest

import _paths
import check_pr

SOLUTION = os.path.join(_paths.ROOT, "practice", "solution")
TEMPLATE = open(os.path.join(_paths.ROOT, "practice", "project", ".github", "pull_request_template.md"), encoding="utf-8").read()
GOOD = open(os.path.join(SOLUTION, "pull-request.md"), encoding="utf-8").read()


def findings(body, level=None, **kw):
    out = check_pr.Checks()
    check_pr.check_body(body, out, **kw)
    return [r["text"] for r in out.rows if level in (None, r["level"])]


def title(text):
    out = check_pr.Checks()
    check_pr.check_title(text, out)
    return [r["level"] for r in out.rows]


class Body(unittest.TestCase):
    def test_good_text_has_no_findings(self):
        self.assertEqual(findings(GOOD, template=TEMPLATE, ai_policy="disclosure", ai_used=True), [])

    def test_empty_section_and_missing_section(self):
        text = GOOD.replace("The comparison is now `>=`. Nothing else in the function changed.", "").replace("## AI use", "## Other")
        fails = " ".join(findings(text, "FAIL", template=TEMPLATE))
        self.assertIn("'What this changes' is empty", fails)
        self.assertIn("'AI use' is missing", fails)

    def test_untouched_template_text(self):
        self.assertTrue(any("only the template text" in f for f in findings("## Notes\n\nDescribe it here\n", "FAIL", template="## Notes\n\nDescribe it here\n")))

    def test_a_heading_with_sub_headings_may_stay_empty(self):
        template = "# Pull request\n## What\n## Why\n"
        self.assertFalse([f for f in findings("# Pull request\n## What\nx tested\n## Why\ny\n", "FAIL", template=template)])

    def test_private_data(self):
        cases = {
            "see /home/maria/work/out.log": "home folder", "in C:\\Users\\Maria\\repo": "home folder", "at /Users/maria/x.py": "home folder",
            "maria@laptop:~/repo$ npm test": "shell prompt", "open file:///x/y": "file://",
            "token ghp_" + "a1B2" * 9: "GitHub token", "key AKIA" + "ABCDEFGH12345678": "AWS key", "-----BEGIN RSA PRIVATE KEY-----": "private key",
        }
        for text, word in cases.items():
            with self.subTest(text=text[:20]):
                self.assertTrue(any(word in f for f in findings(text, "FAIL")), findings(text))

    def test_secrets_are_masked(self):
        token = "ghp_" + "a1B2" * 9
        self.assertNotIn(token, " ".join(findings("x " + token)))

    def test_harmless_paths(self):
        for text in ("/home/runner/work/x", "/Users/you/project", "/home/user/x", "https://example.com/home/page", "src/home/index.js"):
            with self.subTest(text=text):
                self.assertFalse(any("home folder" in f for f in findings(text)))

    def test_ai_policy(self):
        text = GOOD.replace("A coding agent found the comparison and wrote the test. I read the change", "I read the change").replace("## AI use", "## Notes")
        self.assertTrue(any("wants AI use disclosed" in f for f in findings(text, "FAIL", ai_policy="disclosure")))
        self.assertTrue(any("does not accept AI help" in f for f in findings(GOOD, "FAIL", ai_policy="forbids")))
        self.assertTrue(any("not true" in f for f in findings(GOOD + "\nNo AI was used.\n", "FAIL", ai_used=True)))
        self.assertTrue(any("has to be true" in f for f in findings(GOOD + "\nNo AI was used.\n", "WARN")))

    def test_a_heading_is_not_a_disclosure(self):
        start, end = GOOD.index("## AI use"), GOOD.index("- [x]")
        for text in ("", "None", "N/A", "<!-- Which tool? -->", "No AI was used."):
            with self.subTest(text=text):
                body = GOOD[:start] + "## AI use\n\n" + text + "\n\n" + GOOD[end:]
                self.assertTrue(findings(body, "FAIL", template=TEMPLATE, ai_policy="disclosure", ai_used=True))
        body = GOOD[:start] + "## AI use\n\n- [x] I used AI tools for the test\n"
        self.assertEqual(findings(body, "FAIL", ai_policy="disclosure", ai_used=True), [])

    def test_filler_guess_number_and_ping(self):
        text = "This PR aims to be robust. It should work now, 3x faster. cc @octocat. Fixes #1. Tested with `x`. Not tested on Windows."
        warns = " ".join(findings(text, "WARN"))
        for word in ("This PR aims", "robust", "a guess", "3x faster", "@octocat"):
            self.assertIn(word, warns)

    def test_code_is_not_prose(self):
        text = "Fixes #1. Tested, not tested on macOS.\n\n```text\nrobust 40% faster @user TODO\n```\n`@decorator` and `robust`\n"
        self.assertEqual(findings(text), [])

    def test_says_how_it_was_tested(self):
        self.assertTrue(any("how the change was tested" in f for f in findings("The loop was wrong. Fixes #3", "FAIL")))

    def test_placeholder(self):
        self.assertTrue(any("placeholder" in f for f in findings("fixes #<issue number>, tested", "FAIL")))


class Title(unittest.TestCase):
    def test_vague(self):
        for text in ("Fix bug", "fix: bugs", "Update README.md", "Fixes #123", "fix issue", "Minor fixes", "Update", "fix(core): some small errors"):
            with self.subTest(text=text):
                self.assertIn("FAIL", title(text))

    def test_good(self):
        for text in ("Show 3600 seconds as 1h, not 60m", "fix(parser): keep empty lines in block quotes", "Fix crash when the file is empty"):
            with self.subTest(text=text):
                self.assertEqual(title(text), [])

    def test_long_or_full_stop(self):
        self.assertEqual(title("x" * 80 + "."), ["WARN", "WARN"])


class Range(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir.name)
        self.git("init", "-q", "-b", "main")
        self.write("a.py", "".join(f"x{i} = {i}\n" for i in range(40)))
        self.commit("start")

    def git(self, *args, email="dev@example.com"):
        subprocess.run(["git", "-c", "user.name=Dev", "-c", f"user.email={email}", "-c", "core.autocrlf=false", *args], check=True, capture_output=True)

    def write(self, path, text):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def commit(self, message, **kw):
        self.git("add", "-A", **kw)
        self.git("commit", "-q", "-m", message, **kw)

    def check(self, dco=False):
        out = check_pr.Checks()
        check_pr.check_range("main~1..main", out, dco)
        return " | ".join(f"{r['level']} {r['where']} {r['text']}" for r in out.rows)

    def test_clean_commit(self):
        self.write("a.py", "x0 = 1\n" + "".join(f"x{i} = {i}\n" for i in range(1, 40)))
        self.commit("Start counting at one\n\nSigned-off-by: Dev <dev@example.com>")
        result = self.check(dco=True)
        self.assertNotIn("FAIL", result)
        self.assertNotIn("WARN", result)

    def test_whitespace_noise_leftovers_and_odd_files(self):
        self.write("a.py", "".join(f"x{i}  =  {i}\n" for i in range(40)) + "breakpoint()\n")
        self.write("debug.log", "x")
        self.commit("wip")
        result = self.check(dco=True)
        for word in ("only whitespace", "leftover", "debug.log", "clean up before review", "no Signed-off-by"):
            self.assertIn(word, result)

    def test_secret_in_added_line_and_host_in_email(self):
        self.write("b.py", 'path = "/home/maria/data"\n')
        self.commit("Read the data", email="maria@laptop")
        result = self.check()
        self.assertIn("FAIL b.py a path in your home folder", result)
        self.assertIn("name of your computer", result)

    def test_sign_off_has_to_match(self):
        self.write("b.py", "y = 1\n")
        self.commit("Add y\n\nSigned-off-by: Other <other@example.com>")
        self.assertIn("no Signed-off-by", self.check(dco=True))


class Main(unittest.TestCase):
    def run_main(self, *argv):
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            code = check_pr.main(list(argv))
        return code, text.getvalue()

    def test_exit_codes(self):
        self.assertEqual(self.run_main(os.path.join(SOLUTION, "pull-request.md"))[0], 0)
        self.assertEqual(self.run_main(os.path.join(SOLUTION, "bad-pull-request.md"))[0], 2)
        self.assertEqual(self.run_main("--title", "x" * 80)[0], 3)
        self.assertEqual(self.run_main("no-such-file.md")[0], 1)


if __name__ == "__main__":
    unittest.main()
