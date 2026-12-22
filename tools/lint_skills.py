#!/usr/bin/env python3
"""Lint the skills in this repository.

Checks every skills/<name>/SKILL.md against the Agent Skills format
(https://agentskills.io/specification) and the repository's own rules:

* frontmatter present, only known fields, `name` matches the folder,
  lowercase letters, digits and single hyphens, at most 64 characters
* `description` 1 to 1024 characters, `compatibility` at most 500
* SKILL.md body under 250 lines
* every relative link in every Markdown file resolves
* .claude-plugin manifests are valid JSON and agree with each other
* no em dashes, en dashes or double hyphens in prose
* the copies of tools/github_api.py inside the skills are up to date
* every script and reference file of a skill is mentioned in its SKILL.md

Exit code 1 on any problem. Standard library only.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_shared  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|!\[[^\]]*\]\(([^)\s]+)\)")
TEXT_EXT = {".md", ".py", ".sh", ".txt", ".json", ".yml", ".yaml", ".toml", ".html", ".css", ".js", ".svg", ".xml", ".patch"}
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def frontmatter(text):
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end < 0:
        return None, text
    raw, body = text[4:end], text[end + 5:]
    data, current = {}, None
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t")):
            if current is None or not isinstance(data.get(current), dict):
                raise ValueError(f"unexpected indented line: {line!r}")
            key, _, value = line.strip().partition(":")
            data[current][key.strip()] = value.strip()
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"not a key: value line: {line!r}")
        key, value = key.strip(), value.strip()
        if value == "":
            data[key] = {}
        else:
            if value[:1] in "'\"" and value[-1:] == value[:1]:
                value = value[1:-1]
            data[key] = value
        current = key
    return data, body


def check_skill(path, problems):
    folder = os.path.basename(os.path.dirname(path))
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        meta, body = frontmatter(text)
    except ValueError as exc:
        problems.append(f"{path}: frontmatter: {exc}")
        return
    if meta is None:
        problems.append(f"{path}: missing YAML frontmatter")
        return
    for key in meta:
        if key not in ALLOWED:
            problems.append(f"{path}: unknown frontmatter field '{key}'")
    name = meta.get("name", "")
    if not name:
        problems.append(f"{path}: missing name")
    elif name != folder:
        problems.append(f"{path}: name '{name}' must match the folder '{folder}'")
    elif len(name) > 64 or not NAME_RE.match(name):
        problems.append(f"{path}: invalid name '{name}'")
    desc = meta.get("description", "")
    if not isinstance(desc, str) or not 1 <= len(desc) <= 1024:
        problems.append(f"{path}: description must be 1 to 1024 characters (has {len(desc)})")
    comp = meta.get("compatibility", "")
    if isinstance(comp, str) and len(comp) > 500:
        problems.append(f"{path}: compatibility over 500 characters")
    lines = body.count("\n") + 1
    if lines >= 250:
        problems.append(f"{path}: body has {lines} lines, keep SKILL.md under 250")
    if ": " in desc:
        problems.append(f"{path}: ': ' in the description breaks YAML, use another word")
    for part in ("scripts", "references", "assets"):
        for base, dirs, files in os.walk(os.path.join(os.path.dirname(path), part)):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name != "github_api.py" and name not in body:
                    problems.append(f"{path}: {part}/{name} is never mentioned")


def walk_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            yield os.path.join(base, name)


def check_links(path, problems):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    text = re.sub(r"```.*?```", "", text, flags=re.S)  # ignore code blocks
    for m in LINK_RE.finditer(text):
        target = m.group(1) or m.group(2)
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        rel = target.split("#", 1)[0]
        if not rel:
            continue
        resolved = os.path.normpath(os.path.join(os.path.dirname(path), rel))
        if not os.path.exists(resolved):
            problems.append(f"{os.path.relpath(path, ROOT)}: broken link {target}")


def check_dashes(path, problems):
    if os.path.splitext(path)[1] not in TEXT_EXT :
        return
    if path.endswith(".md"):
        with open(path, encoding="utf-8") as fh:
            text = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), fh.read(), flags=re.S)
        for no, line in enumerate(text.splitlines(), 1):
            if " -- " in re.sub(r"`[^`]*`", "", line) and not line.startswith("|"):
                problems.append(f"{os.path.relpath(path, ROOT)}:{no}: double hyphen in prose")
    try:
        with open(path, encoding="utf-8") as fh:
            for no, line in enumerate(fh, 1):
                if "\u2014" in line or "\u2013" in line:
                    problems.append(f"{os.path.relpath(path, ROOT)}:{no}: em or en dash")
    except UnicodeDecodeError:
        pass


def check_manifests(problems):
    try:
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            market = json.load(fh)
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            plugin = json.load(fh)
    except (OSError, ValueError) as exc:
        problems.append(f".claude-plugin: {exc}")
        return
    entries = market.get("plugins") or []
    names = [e.get("name") for e in entries]
    if plugin.get("name") not in names:
        problems.append(".claude-plugin: plugin.json name is not listed in marketplace.json")
    for e in entries:
        if not str(e.get("source", "")).startswith("./"):
            problems.append(".claude-plugin: relative plugin sources must start with ./")
        if e.get("version") and plugin.get("version") and e["version"] != plugin["version"]:
            problems.append(".claude-plugin: version differs between marketplace.json and plugin.json")


def main():
    problems = []
    skills = sorted(os.path.join(ROOT, "skills", d, "SKILL.md") for d in os.listdir(os.path.join(ROOT, "skills"))
                    if os.path.isdir(os.path.join(ROOT, "skills", d)))
    for path in skills:
        if not os.path.isfile(path):
            problems.append(f"{os.path.dirname(path)}: no SKILL.md")
            continue
        check_skill(path, problems)
    for path in walk_files():
        if path.endswith(".md"):
            check_links(path, problems)
        check_dashes(path, problems)
    check_manifests(problems)
    problems += [f"{p}: not the same as tools/github_api.py, run python3 tools/sync_shared.py" for p in sync_shared.out_of_date()]
    for p in problems:
        print(f"error: {p}")
    print(f"{len(skills)} skills checked, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
