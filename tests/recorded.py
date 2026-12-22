"""Record answers of the GitHub API, and play them back in tests.

A recording holds the answers to one script run. Before it is saved it is cut
down to the fields the scripts read, and people are made anonymous: names,
email addresses, home folders and avatars are dropped, logins become person-1, person-2, ...
Long dashes become short ones, so that one style check fits the whole repository.
"""
import hashlib
import json
import os
import re

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "api")
KEEP = {
    "id", "number", "title", "body", "state", "state_reason", "labels", "name", "type", "login", "assignees", "user", "comments", "locked", "draft",
    "created_at", "updated_at", "closed_at", "merged_at", "submitted_at", "html_url", "url", "commit_url", "commit_id", "pull_request", "event", "source",
    "issue", "repository", "full_name", "author_association", "sha", "commit", "message", "author", "parents", "tree", "path", "truncated", "items",
    "total_count", "head", "base", "ref", "filename", "archived", "has_pull_requests", "pull_request_creation_policy", "mirror_url", "fork", "parent",
    "default_branch", "files", "contributing", "pull_request_template", "code_of_conduct_file", "check_runs", "conclusion", "status", "statuses", "context",
    "target_url", "mergeable", "mergeable_state", "position", "in_reply_to_id", "data", "pullRequests", "totalCount", "pageInfo", "hasNextPage",
    "endCursor", "nodes", "isDraft", "createdAt", "updatedAt", "headRefName", "documentation_url",
}
PROFILE = re.compile(r"(github\.com/)([A-Za-z0-9-]+)(?=/?(?:[)\"'<>\s\]\\]|$))")
HOME = re.compile(r"(/home/|/Users/|[A-Za-z]:\\+Users\\+)[\w.-]+")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def key(method, url, body):
    return url if method == "GET" else f"{method} {url} {hashlib.sha256(body or b'').hexdigest()[:16]}"


def useful(path):
    """Is this file of a repository interesting for the rules check? Code in subfolders is not."""
    return "/" not in path or path.count("/") <= 2 and (path.startswith(".") or path.endswith((".md", ".rst", ".txt", ".adoc", ".yml")))


class People:
    """The same login always gets the same invented name."""

    def __init__(self, keep=()):
        self.names, self.keep = {}, {k.lower() for k in keep}

    def name(self, login):
        if not login or login.lower() in self.keep or login.endswith("[bot]") or re.fullmatch(r"person-\d+", login):
            return login
        return self.names.setdefault(login.lower(), f"person-{len(self.names) + 1}")

    def text(self, text):
        text = re.sub(r"(?im)^((?:co-authored|signed-off|reviewed|reported)-by:).*$", r"\1 Somebody <somebody@example.com>", text)
        text = HOME.sub(r"\1user", text)
        text = EMAIL.sub("somebody@example.com", text).replace("\u2014", "-").replace("\u2013", "-")
        text = PROFILE.sub(lambda m: m.group(1) + self.name(m.group(2)), text.replace("@\u200b", "@"))
        text = re.sub(r"(?<![\w/`.])@([A-Za-z0-9][A-Za-z0-9-]*)(?![\w/.])", lambda m: "@" + self.name(m.group(1)), text)
        for login, name in self.names.items():
            if len(login) > 3:
                text = re.sub(rf"(?:(?<![\w-])|(?<=%3A)){re.escape(login)}(?![\w-])", name, text, flags=re.I)
        return text


def collect_logins(value, people):
    if isinstance(value, dict):
        if isinstance(value.get("login"), str):
            people.name(value["login"])
        if isinstance(value.get("full_name"), str) and "/" in value["full_name"]:
            people.name(value["full_name"].split("/")[0])          # forks carry the name of their owner
        for v in value.values():
            collect_logins(v, people)
    elif isinstance(value, list):
        for v in value:
            collect_logins(v, people)


def clean(value, people, inside=""):
    if isinstance(value, dict):
        if "login" in value:
            return {"login": people.name(value["login"]), "type": value.get("type") or "User"}
        if inside == "repository" and "full_name" in value:
            return {"full_name": people.text(value["full_name"])}
        if inside in ("head", "base"):
            return {k: value[k] for k in ("ref", "sha") if k in value}
        if set(value) >= {"path", "mode", "type"}:                                  # a git tree entry
            return {"path": value["path"], "type": value["type"]}
        return {k: clean(v, people, k) for k, v in value.items() if k in KEEP and not (inside == "commit" and k in ("author", "tree", "url"))}
    if isinstance(value, list):
        if value and isinstance(value[0], dict) and "mode" in value[0]:
            value = [i for i in value if i["type"] == "blob" and useful(i["path"])]
        return [clean(v, people, inside) for v in value]
    return people.text(value) if isinstance(value, str) else value


class Recorder:
    """Wraps the real transport and keeps every answer."""

    def __init__(self, transport):
        self.transport, self.answers = transport, {}

    def __call__(self, method, url, headers, body=None, timeout=30):
        status, answer_headers, data = self.transport(method, url, headers, body)
        self.answers[key(method, url, body)] = (status, answer_headers, data)
        return status, answer_headers, data

    def save(self, name, argv, date, keep_logins=()):
        people, parsed = People(keep_logins), {}
        for url, (status, headers, data) in self.answers.items():
            is_api = "raw.githubusercontent.com" not in url
            value = json.loads(data or b"null") if is_api else data.decode("utf-8", "replace") if status == 200 else None
            parsed[url] = (status, headers, value)
            collect_logins(value, people)
        answers = {}
        for url, (status, headers, value) in parsed.items():
            kept = {h: headers[h] for h in ("link", "location") if h in headers}
            answers[people.text(url)] = {"status": status, "headers": kept, "body": clean(value, people)}
        os.makedirs(FOLDER, exist_ok=True)
        with open(os.path.join(FOLDER, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"argv": argv, "recorded": date, "answers": answers}, fh, indent=1, ensure_ascii=False, sort_keys=True)
            fh.write("\n")


class Player:
    """Answers from a recording. A request that was not recorded is an error."""

    def __init__(self, name):
        with open(os.path.join(FOLDER, name + ".json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.argv, self.recorded, self.answers = data["argv"], data["recorded"], data["answers"]
        self.requests = []

    def __call__(self, method, url, headers, body=None, timeout=30):
        self.requests.append((method, url, headers))
        answer = self.answers.get(key(method, url, body))
        if answer is None:
            raise AssertionError(f"not in the recording: {method} {url}")
        value = answer["body"]
        data = b"" if value is None else (value if isinstance(value, str) else json.dumps(value)).encode()
        return answer["status"], dict(answer["headers"]), data
