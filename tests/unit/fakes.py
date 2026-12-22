"""A pretend GitHub for tests that need an exact situation."""
import contextlib
import io
import json
from datetime import datetime, timedelta, timezone

NOW = datetime.now(timezone.utc)


def days_ago(days):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def issue(number=7, title="format_duration shows one hour as 60m", **kw):
    out = {"number": number, "title": title, "state": "open", "body": "Steps to reproduce:\n1. run it\n\nExpected 1h", "labels": [{"name": "bug"}], "assignees": [],
           "locked": False, "comments": 0, "created_at": days_ago(30), "updated_at": days_ago(3), "closed_at": None, "user": {"login": "reporter", "type": "User"},
           "html_url": f"https://github.com/o/r/issues/{number}", "url": f"https://api.github.com/repos/o/r/issues/{number}"}
    out.update(kw)
    return out


def pull(number, title, state="open", merged=False, body="", **kw):
    out = issue(number, title, state=state, body=body, html_url=f"https://github.com/o/r/pull/{number}", labels=[],
                pull_request={"merged_at": days_ago(1) if merged else None}, closed_at=None if state == "open" else days_ago(1))
    out.update(kw)
    return out


def linked(item, repo="o/r"):
    return {"event": "cross-referenced", "source": {"type": "issue", "issue": dict(item, repository={"full_name": repo})}}


def comment(body, login="someone", role="NONE", days=5):
    return {"event": "commented", "body": body, "user": {"login": login, "type": "User"}, "author_association": role, "created_at": days_ago(days),
            "html_url": "https://github.com/o/r/issues/7#issuecomment-1"}


class Fake:
    """Answers by the longest matching part of the address. Unknown addresses give 404."""

    def __init__(self, answers):
        self.answers, self.requests = answers, []

    def __call__(self, method, url, headers, body=None, timeout=30):
        self.requests.append((method, url, headers, body))
        for part in sorted(self.answers, key=len, reverse=True):
            if part in url:
                answer = self.answers[part]
                if isinstance(answer, tuple):
                    return answer
                return 200, {}, answer.encode() if isinstance(answer, str) else json.dumps(answer).encode()
        return 404, {}, b'{"message": "Not Found"}'


@contextlib.contextmanager
def github(module, transport, token=""):
    """Use this transport for module.GitHub, with exactly this token."""
    client, original = module.GitHub, module.GitHub.transport
    init = client.__init__

    def patched(self, token_=None, budget=30):
        init(self, token=token, budget=budget)

    client.transport, client.__init__ = staticmethod(transport), patched
    try:
        yield transport
    finally:
        client.transport, client.__init__ = staticmethod(original), init


def run(module, transport, *argv, token=""):
    text = io.StringIO()
    with github(module, transport, token), contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
        code = module.main(list(argv))
    return code, text.getvalue()
