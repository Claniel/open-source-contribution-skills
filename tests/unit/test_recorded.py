"""Play recorded answers of the GitHub API back through the scripts."""
import glob
import json
import os
import re
import unittest
from datetime import datetime, timezone

import _paths  # noqa: F401
import check_duplicates
import check_rules
import issue_scout
import pr_status
import recorded
from fakes import run

MODULES = {"rules": check_rules, "duplicates": check_duplicates, "scout": issue_scout, "status": pr_status}


def play(name):
    module, player = MODULES[name.split("-")[0]], recorded.Player(name)
    now = datetime.strptime(player.recorded, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    original = getattr(module, "datetime", None)
    if original:
        module.datetime = Clock
    try:
        return run(module, player, *player.argv)
    finally:
        if original:
            module.datetime = original


class Playback(unittest.TestCase):
    #          recording                  exit code, words in the output
    EXPECTED = {
        "rules-click": (2, "only collaborators can open pull requests", "https://palletsprojects.com/contributing/", "MUST  Issue first", "CHANGES.md changes together with fixes"),
        "rules-jsoup": (2, "STOP  AI policy", "we do not accept code that has been generated in whole or part by AI/LLMs", "commands: mvn test"),
        "rules-pytest": (3, "MUST  AI policy: AI use has to be disclosed", "``Assisted-by:`` trailer", "one small file per change in changelog/".capitalize()),
        "rules-containerd": (3, "OK    AI policy: AI help is accepted with rules", "MUST  DCO: sign off every commit", "decide or to do: DCO."),
        "status-rich-3702": (3, "asked for changes", "no answer yet to @person-2 on rich/live.py", "I think just `Live`", "merge conflict with main"),
        "rules-elasticsearch-py": (3, "Using AI to write code is fine.", "MUST  CLA", "15 of the last 17 commits use the 'fix: ...' style"),
        "scout-list-rich": (0, "READY  75  #4284", "4 of them hidden as taken or declined"),
        "scout-check-rich-4245": (2, "TAKEN"),
        "scout-check-rich-4284": (2, "SKIP", "only collaborators can open pull requests here", "says what should happen"),
        "duplicates-rich-4245": (2, "STOP  open pull request #4287", "says it fixes this issue", "LOOK  open pull request #4110"),
        "duplicates-rich-4284": (3, "LOOK  open pull request #4131", "touches rich/cells.py", "Not searched"),
    }

    def test_recordings(self):
        for name, (code, *words) in self.EXPECTED.items():
            with self.subTest(name):
                got, text = play(name)
                self.assertEqual(got, code, text)
                for word in words:
                    self.assertIn(word, text)

    def test_every_recording_is_used(self):
        names = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(recorded.FOLDER, "*.json"))}
        self.assertEqual(names, set(self.EXPECTED))


def strings(value):
    if isinstance(value, dict):
        for item in value.items():
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value


class Private(unittest.TestCase):
    def test_no_personal_data_in_recordings(self):
        for path in glob.glob(os.path.join(recorded.FOLDER, "*.json")):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            data = json.loads(text)
            with self.subTest(os.path.basename(path)):
                self.assertEqual({m for s in strings(data) for m in recorded.EMAIL.findall(s)} - {"somebody@example.com"}, set())
                self.assertNotIn("avatar", text)
                self.assertEqual({m.group(0).rstrip("\\").split("/")[-1].split("\\")[-1] for s in strings(data) for m in recorded.HOME.finditer(s)} - {"user"}, set())
                self.assertFalse(re.search(r"\bgh[pousr]_\w{20}|Bearer ", text))
                owner = next(a for a in data["argv"] if "/" in a).split("/")[0].lower()
                for login in re.findall(r'"login": "([^"]+)"', text):
                    self.assertTrue(re.fullmatch(r"person-\d+|.*\[bot\]", login) or login.lower() == owner, login)

    def test_logins_in_addresses(self):
        people = recorded.People()
        people.name("RealName")
        self.assertEqual(people.text("https://api.github.com/search/issues?q=is%3Apr+author%3ARealName"), "https://api.github.com/search/issues?q=is%3Apr+author%3Aperson-1")

    def test_profile_links(self):
        text = recorded.People(["pallets"]).text('<a href="https://github.com/RealName">RealName</a> https://github.com/pallets https://github.com/pallets/click')
        self.assertEqual(text, '<a href="https://github.com/person-1">person-1</a> https://github.com/pallets https://github.com/pallets/click')

    def test_cleaning(self):
        people = recorded.People(["pallets"])
        value = {"user": {"login": "RealName", "type": "User", "avatar_url": "x"}, "node_id": "x",
                 "body": "Thanks @RealName, mail me at me@corp.example.org, see /home/real/x\n\nCo-authored-by: Real Name <a@b.example>\nsee @pallets"}
        recorded.collect_logins(value, people)
        self.assertEqual(recorded.clean(value, people), {
            "user": {"login": "person-1", "type": "User"},
            "body": "Thanks @person-1, mail me at somebody@example.com, see /home/user/x\n\nCo-authored-by: Somebody <somebody@example.com>\nsee @pallets"})


if __name__ == "__main__":
    unittest.main()
