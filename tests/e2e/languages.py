#!/usr/bin/env python3
"""Run prove_fix.py with the real test runners of several languages.

For each one a tiny project with a planted bug is written to a temporary
folder, then the proof has to come out right: one test fails before and passes
after, one unrelated test fails both times and must not be blamed on the fix.

    python3 tests/e2e/languages.py pytest unittest node go cargo jest vitest rspec phpunit maven
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROVE = os.path.join(ROOT, "skills", "prove-bug-fix", "scripts", "prove_fix.py")
PY = f'"{sys.executable}"'

PY_SOURCE = "def last(items):\n    return items[len(items) - 2]\n"
PY_FIX = ("len(items) - 2", "len(items) - 1")
JS_SOURCE = "exports.last = (items) => items[items.length - 2];\n"
JS_FIX = ("items.length - 2", "items.length - 1")
POM = """<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion><groupId>demo</groupId><artifactId>demo</artifactId>
<version>1</version><properties><maven.compiler.release>17</maven.compiler.release><project.build.sourceEncoding>UTF-8</project.build.sourceEncoding></properties>
<dependencies><dependency><groupId>org.junit.jupiter</groupId><artifactId>junit-jupiter</artifactId><version>5.11.4</version><scope>test</scope></dependency></dependencies>
<build><plugins><plugin><artifactId>maven-surefire-plugin</artifactId><version>3.5.2</version></plugin></plugins></build></project>
"""

# name: files of the project, the fix, the new test file, setup in the checkout, folder to link, command for the new test, command for the suite
PROJECTS = {
    "unittest": dict(
        files={"items.py": PY_SOURCE, "tests/__init__.py": "", "tests/test_old.py": "import unittest\n\n\nclass Old(unittest.TestCase):\n    def test_broken_before(self):\n        self.assertEqual(1, 2)\n"},
        fix=("items.py", *PY_FIX),
        test=("tests/test_last.py", "import unittest\n\nfrom items import last\n\n\nclass Last(unittest.TestCase):\n    def test_last(self):\n        self.assertEqual(last([1, 2, 3]), 3)\n"),
        one=f"{PY} -m unittest tests.test_last", all=f"{PY} -m unittest"),
    "pytest": dict(
        files={"items.py": PY_SOURCE, "conftest.py": "", "tests/test_old.py": "def test_broken_before():\n    assert 1 == 2\n"},
        fix=("items.py", *PY_FIX), test=("tests/test_last.py", "from items import last\n\n\ndef test_last():\n    assert last([1, 2, 3]) == 3\n"),
        one=f"{PY} -m pytest -q -p no:cacheprovider tests/test_last.py", all=f"{PY} -m pytest -p no:cacheprovider"),
    "node": dict(
        files={"items.js": JS_SOURCE, "test/old.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\ntest('broken before', () => assert.equal(1, 2));\n"},
        fix=("items.js", *JS_FIX),
        test=("test/last.test.js", "const test = require('node:test');\nconst assert = require('node:assert');\nconst { last } = require('../items.js');\ntest('last item', () => assert.equal(last([1, 2, 3]), 3));\n"),
        one="node --test test/last.test.js", all="node --test"),
    "jest": dict(
        files={"items.js": JS_SOURCE, ".gitignore": "node_modules\n", "package.json": '{"private": true, "scripts": {"test": "jest"}}\n', "test/old.test.js": "test('broken before', () => expect(1).toBe(2));\n"},
        fix=("items.js", *JS_FIX), test=("test/last.test.js", "const { last } = require('../items.js');\ntest('last item', () => expect(last([1, 2, 3])).toBe(3));\n"),
        setup="npm install --no-save --no-audit --no-fund jest", link="node_modules", one="npx jest test/last.test.js", all="npx jest"),
    "vitest": dict(
        files={"items.mjs": "export const last = (items) => items[items.length - 2];\n", ".gitignore": "node_modules\n", "package.json": '{"private": true}\n',
               "test/old.test.mjs": "import { expect, test } from 'vitest';\ntest('broken before', () => expect(1).toBe(2));\n"},
        fix=("items.mjs", *JS_FIX),
        test=("test/last.test.mjs", "import { expect, test } from 'vitest';\nimport { last } from '../items.mjs';\ntest('last item', () => expect(last([1, 2, 3])).toBe(3));\n"),
        setup="npm install --no-save --no-audit --no-fund vitest", link="node_modules", one="npx vitest run test/last.test.mjs", all="npx vitest run"),
    "go": dict(
        files={"go.mod": "module example.com/items\n\ngo 1.21\n", "items.go": "package items\n\nfunc Last(items []int) int { return items[len(items)-2] }\n",
               "old_test.go": 'package items\n\nimport "testing"\n\nfunc TestBrokenBefore(t *testing.T) { t.Error("one is not two") }\n'},
        fix=("items.go", "len(items)-2", "len(items)-1"),
        test=("last_test.go", 'package items\n\nimport "testing"\n\nfunc TestLast(t *testing.T) {\n\tif got := Last([]int{1, 2, 3}); got != 3 {\n\t\tt.Errorf("got %d", got)\n\t}\n}\n'),
        one="go test -v -run TestLast ./...", all="go test -v ./..."),
    "cargo": dict(
        files={"Cargo.toml": '[package]\nname = "items"\nversion = "0.1.0"\nedition = "2021"\n', ".gitignore": "target\nCargo.lock\n",
               "src/lib.rs": "pub fn last(items: &[i32]) -> i32 {\n    items[items.len() - 2]\n}\n", "tests/old.rs": "#[test]\nfn broken_before() {\n    assert_eq!(1, 2);\n}\n"},
        fix=("src/lib.rs", "items.len() - 2", "items.len() - 1"),
        test=("tests/last.rs", "#[test]\nfn last_item() {\n    assert_eq!(items::last(&[1, 2, 3]), 3);\n}\n"),
        one="cargo test --test last", all="cargo test --no-fail-fast"),
    "rspec": dict(
        files={"lib/items.rb": "def last(items)\n  items[items.length - 2]\nend\n", "spec/old_spec.rb": "RSpec.describe 'old' do\n  it('is broken before') { expect(1).to eq(2) }\nend\n"},
        fix=("lib/items.rb", "items.length - 2", "items.length - 1"),
        test=("spec/last_spec.rb", "require_relative '../lib/items'\nRSpec.describe 'last' do\n  it('returns the last item') { expect(last([1, 2, 3])).to eq(3) }\nend\n"),
        one="rspec spec/last_spec.rb", all="rspec"),
    "phpunit": dict(
        files={"src/items.php": "<?php\nfunction last_item(array $items) { return $items[count($items) - 2]; }\n",
               "tests/OldTest.php": "<?php\nuse PHPUnit\\Framework\\TestCase;\nfinal class OldTest extends TestCase { public function testBrokenBefore(): void { $this->assertSame(1, 2); } }\n"},
        fix=("src/items.php", "count($items) - 2", "count($items) - 1"),
        test=("tests/LastTest.php", "<?php\nuse PHPUnit\\Framework\\TestCase;\nrequire_once __DIR__ . '/../src/items.php';\n"
              "final class LastTest extends TestCase { public function testLast(): void { $this->assertSame(3, last_item([1, 2, 3])); } }\n"),
        one="phpunit --do-not-cache-result tests/LastTest.php", all="phpunit --do-not-cache-result tests"),
    "maven": dict(
        files={"pom.xml": POM, ".gitignore": "target\n", "src/main/java/demo/Items.java": "package demo;\n\npublic class Items {\n    public static int last(int[] items) { return items[items.length - 2]; }\n}\n",
               "src/test/java/demo/OldTest.java": "package demo;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\nimport org.junit.jupiter.api.Test;\n\nclass OldTest {\n    @Test\n    void brokenBefore() { assertEquals(1, 2); }\n}\n"},
        fix=("src/main/java/demo/Items.java", "items.length - 2", "items.length - 1"),
        test=("src/test/java/demo/LastTest.java", "package demo;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\nimport org.junit.jupiter.api.Test;\n\nclass LastTest {\n    @Test\n"
              "    void lastItem() { assertEquals(3, Items.last(new int[] {1, 2, 3})); }\n}\n"),
        one="mvn -B -q test -Dtest=LastTest -Dstyle.color=never", all="mvn -B test -Dmaven.test.failure.ignore=false", junit="target/surefire-reports/TEST-*.xml"),
}


def write(repo, path, text):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "core.autocrlf=false", *args], cwd=repo, check=True)


def check(name):
    p = PROJECTS[name]
    root = tempfile.mkdtemp(prefix=f"lang-{name}-")
    repo = os.path.join(root, "repo")
    os.makedirs(repo)
    try:
        for path, text in p["files"].items():
            write(repo, path, text)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "start")
        git(repo, "switch", "-q", "-c", "fix")
        if p.get("setup"):
            subprocess.run(p["setup"], shell=True, cwd=repo, check=True, stdout=subprocess.DEVNULL)
        path, old, new = p["fix"]
        write(repo, path, p["files"][path].replace(old, new))
        write(repo, *p["test"])
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "Return the last item")
        command = [sys.executable, PROVE, "--base", "main", "--test", p["one"], "--suite", p["all"], "--json"]
        command += ["--link", p["link"]] if p.get("link") else []
        for junit in ([], ["--junit", p["junit"]]) if p.get("junit") else ([],):
            proc = subprocess.run(command + junit, cwd=repo, capture_output=True, text=True, encoding="utf-8")
            if proc.returncode != 0:
                raise SystemExit(f"FAILED {name}: exit code {proc.returncode}\n{proc.stdout[-6000:]}\n{proc.stderr[-2000:]}")
            ev = json.loads(proc.stdout)
            got = [ev["test"]["before"]["counts"], ev["test"]["after"]["counts"], ev["suite"]["before"]["counts"], ev["suite"]["after"]["counts"]]
            want = [[0, 1, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]]
            if name == "maven" and not junit:      # "mvn -q" prints no summary when everything passes
                want[1] = got[1] if got[1] is None else want[1]
            if got != want or len(ev["old_failures"]) != 1 or ev["new_failures"]:
                raise SystemExit(f"FAILED {name}: counts {got}, old failures {ev['old_failures']}, new failures {ev['new_failures']}\n{ev['suite']['after']['output'][-3000:]}")
            print(f"ok  {name}{' with --junit' if junit else ''}: {ev['old_failures'][0]} was there before, the new test is proven", flush=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    names = sys.argv[1:] or list(PROJECTS)
    unknown = [n for n in names if n not in PROJECTS]
    if unknown:
        raise SystemExit("unknown: " + ", ".join(unknown))
    for name in names:
        check(name)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")      # pipes on Windows use an old code page
    main()
