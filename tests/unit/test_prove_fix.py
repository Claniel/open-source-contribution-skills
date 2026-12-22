import os
import subprocess
import sys
import tempfile
import unittest

import _paths  # noqa: F401
import prove_fix


class Counts(unittest.TestCase):
    CASES = {
        "pytest": ("FAILED tests/test_a.py::test_x - assert 1 == 2\n=========== 1 failed, 11 passed, 2 skipped in 0.12s ===========\n", (11, 1, 2), {"tests/test_a.py::test_x"}),
        "pytest quiet": ("1 failed, 3 passed, 1 error in 1.20s\n", (3, 2, 0), set()),
        "unittest": ("FAIL: test_x (tests.test_a.A)\n----\nRan 6 tests in 0.001s\n\nFAILED (failures=1, errors=1, skipped=1)\n", (3, 2, 1), {"test_x (tests.test_a.A)"}),
        "unittest ok": ("Ran 6 tests in 0.001s\n\nOK\n", (6, 0, 0), set()),
        "jest": ("  \u25cf last item\n\nTests:       1 failed, 2 passed, 3 total\n", (2, 1, 0), {"last item"}),
        "vitest": (" \u00d7 test/a.test.ts > last item 4ms\n      Tests  1 failed | 1 passed (2)\n", (1, 1, 0), {"test/a.test.ts > last item"}),
        "node": ("not ok 1 - last item\n# tests 2\n# pass 1\n# fail 1\n# skipped 0\n", (1, 1, 0), {"last item"}),
        "go": ("--- PASS: TestA (0.00s)\n--- FAIL: TestB (0.00s)\nFAIL\n", (1, 1, 0), {"TestB"}),
        "cargo": ("test a ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured\ntest b ... FAILED\ntest result: FAILED. 0 passed; 1 failed; 2 ignored; 0 measured\n",
                  (1, 1, 2), {"b"}),
        "rspec": ("4 examples, 1 failure, 1 pending\n\nrspec ./spec/a_spec.rb:3 # x\n", (2, 1, 1), {"./spec/a_spec.rb:3"}),
        "phpunit": ("1) ATest::testX\nFAILURES!\nTests: 4, Assertions: 4, Failures: 1, Skipped: 1.\n", (2, 1, 1), {"ATest::testX"}),
        "phpunit ok": ("OK (4 tests, 9 assertions)\n", (4, 0, 0), set()),
        "maven": ("[ERROR]   ATest.x:9 expected: <1> but was: <2>\n[ERROR] Tests run: 3, Failures: 1, Errors: 0, Skipped: 1\n", (1, 1, 1), {"ATest.x:9"}),
        "unknown": ("everything is fine\n", None, set()),
    }

    def test_summaries_of_test_runners(self):
        for name, (text, counts, names) in self.CASES.items():
            with self.subTest(name):
                self.assertEqual(prove_fix.count_tests(text), counts)
                self.assertEqual(prove_fix.failed_names(text), names)

    def test_junit(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "r.xml"), "w", encoding="utf-8") as fh:
                fh.write('<testsuite><testcase classname="A" name="x"/><testcase classname="A" name="y"><failure/></testcase><testcase name="z"><skipped/></testcase></testsuite>')
            self.assertEqual(prove_fix.read_junit(folder, "*.xml"), ((1, 1, 1), {"A.y"}))
            self.assertEqual(prove_fix.read_junit(folder, "no/*.xml"), (None, set()))


def result(code, output="", counts=None, failed=()):
    return {"code": code, "output": output, "counts": counts, "failed": set(failed), "codes": [code]}


class Judge(unittest.TestCase):
    def evidence(self, before, after, **kw):
        return dict({"test": {"command": "t", "before": before, "after": after}, "source_files": ["a.py"], "test_files": ["test_a.py"], "untracked": []}, **kw)

    def test_proven(self):
        ev = self.evidence(result(1, "assert 1 == 2"), result(0))
        self.assertEqual(prove_fix.judge(ev), 0)

    def test_wrong_reasons(self):
        for output in ("ModuleNotFoundError: No module named 'x'", "SyntaxError: invalid", "collected 0 items", "error: could not compile `x`"):
            with self.subTest(output):
                self.assertEqual(prove_fix.judge(self.evidence(result(1, output), result(0))), 2)
        self.assertEqual(prove_fix.judge(self.evidence(result(127), result(0))), 2)

    def test_file_not_found_can_be_the_bug(self):
        ev = self.evidence(result(1, "FileNotFoundError: No such file or directory", (0, 1, 0)), result(0))
        self.assertEqual(prove_fix.judge(ev), 0)

    def test_unstable(self):
        after = result(0)
        after["codes"] = [0, 1, 0]
        self.assertEqual(prove_fix.judge(self.evidence(result(1), after)), 2)

    def test_missing_command_is_the_only_message(self):
        ev = self.evidence(result(127, "sh: pythn: not found"), result(127), suite={"command": "pythn", "before": result(127), "after": result(127)})
        self.assertEqual(prove_fix.judge(ev), 2)
        self.assertEqual((len(ev["problems"]), ev["notes"]), (1, []))
        self.assertIn("not found", ev["problems"][0])

    def test_suite(self):
        def suite(before, after):
            return {"command": "s", "before": before, "after": after}
        old = result(1, "", (5, 1, 0), ["old"])
        ev = self.evidence(result(1), result(0), suite=suite(old, result(1, "", (6, 1, 0), ["old"])))
        self.assertEqual((prove_fix.judge(ev), ev["old_failures"], ev["new_failures"]), (0, ["old"], []))
        ev = self.evidence(result(1), result(0), suite=suite(old, result(1, "", (5, 2, 0), ["old", "new"])))
        self.assertEqual((prove_fix.judge(ev), ev["new_failures"]), (2, ["new"]))
        ev = self.evidence(result(1), result(0), suite=suite(result(1), result(1)))
        self.assertEqual(prove_fix.judge(ev), 3)      # nothing readable to compare
        ev = self.evidence(result(1), result(0), suite=suite(result(0, "", (9, 0, 0)), result(0, "", (4, 0, 0))))
        self.assertEqual(prove_fix.judge(ev), 3)      # fewer tests than before

    def test_no_fix_in_the_branch(self):
        self.assertEqual(prove_fix.judge(self.evidence(result(1), result(0), source_files=[])), 2)


class Text(unittest.TestCase):
    def table(self, before, after):
        ev = {"base": "a" * 40, "test": {"command": "t", "before": result(1), "after": result(0)}, "run": {"command": "r", "before": result(0, before), "after": result(0, after)}}
        return prove_fix.markdown(ev, 12)

    def test_real_run(self):
        self.assertIn("| `3600 -> 60m` | `3600 -> 1h` |", self.table("3600 -> 60m\n", "3600 -> 1h\n"))
        self.assertIn("| exit code 0 | exit code 0, different output |", self.table("a\nb\n", "a\nc\n"))
        self.assertIn("Real run after:", self.table("a\nb\n", "a\nc\n"))

    def test_excerpt_keeps_the_reason(self):
        log = "\n".join(["collecting"] * 40 + ["FAIL: test_x", "=====", "", "AssertionError: '60m' != '1h'"] + ["teardown"] * 40)
        text = prove_fix.excerpt(log)
        self.assertIn("'60m' != '1h'", text)
        self.assertLessEqual(len(text.splitlines()), 13)


class Scrub(unittest.TestCase):
    def test_folders_and_home(self):
        home = os.path.expanduser("~")
        folder = os.path.join(home, "work", "repo")
        text = prove_fix.scrub(f"{folder}{os.sep}a.py:3 in {folder} and {home}{os.sep}other", folder)
        self.assertTrue(text.startswith("a.py:3 in . and"))
        if len(home) > 3:
            self.assertNotIn(home, text)


class Worktrees(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.repo = os.path.join(self.dir.name, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.write("value.txt", "wrong")
        self.write(".gitignore", "deps\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        self.git("switch", "-q", "-c", "fix")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com", "-c", "core.autocrlf=false", *args],
                              cwd=self.repo, check=True, capture_output=True, text=True).stdout

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def prove(self, *extra):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = prove_fix.main(["--repo", self.repo, "--base", "main", "--test", f'"{sys.executable}" tests/check.py', *extra])
        return code, out.getvalue()

    CHECK = "import sys\nsys.exit(open('value.txt').read() != 'right')\n"

    def test_uncommitted_work_is_used_and_left_alone(self):
        self.write("value.txt", "right")
        self.write("tests/check.py", self.CHECK)
        before = self.git("status", "--porcelain")
        code, text = self.prove()
        self.assertEqual(code, 3, text)       # proven, with a note about files that are not committed
        self.assertIn("not committed", text)
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(self.git("worktree", "list").count("\n"), 1)
        self.assertEqual(self.git("branch", "--list").split(), ["*", "fix", "main"])

    def test_caches_are_not_part_of_the_fix(self):
        self.write("value.txt", "right")
        self.write("tests/check.py", self.CHECK)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fix")
        self.write("tests/__pycache__/check.cpython-313.pyc", "x")
        self.assertEqual(self.prove()[0], 0)

    @unittest.skipIf(os.name == "nt", "symbolic links need extra rights on Windows")
    def test_linked_folder_survives(self):
        self.write("deps/lib.txt", "installed")
        self.write("value.txt", "right")
        self.write("tests/check.py", "assert open('deps/lib.txt').read()\n" + self.CHECK)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fix")
        code, text = self.prove("--link", "deps")
        self.assertEqual(code, 0, text)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "deps", "lib.txt")))

    def test_token_is_not_given_to_the_project(self):
        self.write("value.txt", "right")
        self.write("tests/check.py", "import os\nassert 'GITHUB_TOKEN' not in os.environ\n" + self.CHECK)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fix")
        os.environ["GITHUB_TOKEN"] = "x"
        self.addCleanup(os.environ.pop, "GITHUB_TOKEN", None)
        self.assertEqual(self.prove()[0], 0)

    def test_nothing_changed(self):
        code, text = self.prove()
        self.assertEqual(code, 1)
        self.assertIn("no changes", text)

    def test_timeout(self):
        self.write("value.txt", "right")
        self.write("tests/check.py", "import time\ntime.sleep(30)\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fix")
        code, text = self.prove("--timeout", "1")
        self.assertEqual(code, 2)
        self.assertIn("timed out", text)


if __name__ == "__main__":
    unittest.main()
