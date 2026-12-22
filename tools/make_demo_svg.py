#!/usr/bin/env python3
"""Draw docs/demo.svg from real script output.

The first two parts play the recorded API answers from tests/fixtures/api, the
last one runs the proof on the practice project. To keep it short, lines are
left out, and the table does not repeat the commands. Nothing else is changed.
The command lines show the script name without its path.
"""
import contextlib
import html
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
import _paths  # noqa: E402,F401
import check_duplicates  # noqa: E402
import check_rules  # noqa: E402
import prove_fix  # noqa: E402
from recorded import Player  # noqa: E402

WIDTH, LEFT, SIZE, STEP = 1040, 26, 13.5, 21
COLORS = {"STOP": "#ff7a59", "MUST": "#ffc857", "LOOK": "#ffc857", "OK": "#6fd3ac", "Result": "#ffffff", "$": "#b9a7ff", ">": "#d9d1f7", "http": "#9b8fc7"}


def play(module, name):
    player, text = Player(name), io.StringIO()
    original = module.GitHub.transport
    module.GitHub.transport = staticmethod(player)
    tokens = {k: os.environ.pop(k) for k in ("GITHUB_TOKEN", "GH_TOKEN") if k in os.environ}
    try:
        with contextlib.redirect_stdout(text):
            module.main(player.argv)
    finally:
        module.GitHub.transport = staticmethod(original)
        os.environ.update(tokens)
    return text.getvalue().splitlines()


def proof():
    folder = tempfile.mkdtemp()
    repo, text = os.path.join(folder, "friendly-time"), io.StringIO()
    shutil.copytree(os.path.join(ROOT, "practice", "project"), repo, ignore=shutil.ignore_patterns("__pycache__"))
    dates = {"GIT_AUTHOR_DATE": "2026-12-22T12:00:00Z", "GIT_COMMITTER_DATE": "2026-12-22T12:00:00Z"}

    def git(*args):
        subprocess.run(["git", "-c", "user.name=Practice", "-c", "user.email=practice@example.com", *args], cwd=repo, check=True, env=dict(os.environ, **dates))
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "Release 0.4.0")
    git("switch", "-q", "-c", "fix")
    for name in ("test.patch", "fix.patch"):
        git("apply", os.path.join(ROOT, "practice", "solution", name))
    git("commit", "-q", "-a", "-m", "Show exact units as one unit")
    try:
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
            prove_fix.main(["--repo", repo, "--base", "main", "--test", "python3 -m unittest tests.test_format.FormatDuration.test_exact_units", "--suite", "python3 -m unittest",
                            "--run", "python3 -m friendly_time 3600"])
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return text.getvalue().splitlines()


def pick(lines, *patterns):
    """The first line for each pattern, in the order of the output."""
    chosen = {next(i for i, line in enumerate(lines) if re.search(p, line)) for p in patterns}
    return [lines[i] for i in sorted(chosen)]


def table(lines):
    """The Markdown table with its columns lined up."""
    rows = [[c.strip() for c in line.strip("| ").split(" | ")] for line in lines if line.startswith("| ") and "---" not in line]
    rows = [[re.sub(r": `.*", "", first)] + [c.replace("`", "") for c in rest] for first, *rest in rows]
    widths = [max(len(r[i]) for r in rows) for i in range(3)]
    return ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows]


def draw(parts):
    out, y = [], 62
    for part in parts:
        for line in part:
            word = line.split(" ")[0]
            key = "$" if line.startswith("$") else "http" if line.strip().startswith("https://") else ">" if line.strip().startswith(">") else word.rstrip(":")
            color = COLORS.get(key, "#efeaff")
            bold = ' font-weight="700"' if key in ("Result", "$") else ""
            line = re.sub(r"^\$ (?= )", "  ", line)
            text = html.escape(line if len(line) <= 122 else line[:119].rstrip() + "...")
            mark = re.match(r"(STOP|MUST|LOOK|OK)\b", line)
            if mark:
                text = f'<tspan font-weight="700">{mark.group(1)}</tspan><tspan fill="#efeaff">{text[len(mark.group(1)):]}</tspan>'
            out.append(f'<text x="{LEFT}" y="{y}" fill="{color}"{bold} xml:space="preserve">{text}</text>')
            y += STEP
        y += 16
    height = y - 6
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Terminal output of three skills for open source contributions">
<title>Contribution rules, duplicate pull requests and a proven bug fix</title>
<rect width="{WIDTH}" height="{height}" rx="14" fill="#1a1338"/>
<rect x="0" y="0" width="{WIDTH}" height="6" rx="3" fill="#ff7a59"/>
<text x="{LEFT}" y="34" font-family="ui-sans-serif, -apple-system, Segoe UI, Helvetica, Arial, sans-serif" font-size="13" fill="#9b8fc7">before you write code, and before you open the pull request</text>
<g font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', 'Liberation Mono', monospace" font-size="{SIZE}">
{chr(10).join(out)}
</g></svg>
'''


def main():
    rules = play(check_rules, "rules-jsoup")
    dup = play(check_duplicates, "duplicates-rich-4245")
    done = proof()
    ai = next(i for i, line in enumerate(rules) if " AI policy: " in line)
    parts = [
        ["$ check_rules.py jhy/jsoup"] + rules[ai:ai + 3] + pick(rules, r"^Result: "),
        ["$ check_duplicates.py Textualize/rich#4245 --files rich/text.py"] + [dup[0]] + [line for i, line in enumerate(dup) if line.startswith("STOP") or i and dup[i - 1].startswith("STOP")][:2] + pick(dup, r"^Result: "),
        ['$ prove_fix.py --base main --suite "python3 -m unittest" --run "python3 -m friendly_time 3600" \\',
         '$     --test "python3 -m unittest tests.test_format.FormatDuration.test_exact_units"'] + table(done) + pick(done, r"^Result: "),
    ]
    with open(os.path.join(ROOT, "docs", "demo.svg"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(draw(parts))
    for part in parts:
        print("\n".join(part) + "\n")


if __name__ == "__main__":
    main()
