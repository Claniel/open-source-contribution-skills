"""Small read-only GitHub client used by the scripts in this repository.

Standard library only. It never writes: there is no POST except the GraphQL
endpoint, which is used for queries only and needs a token.

Polite by design: every script has a request budget, answers are cached for
the run, and a rate limit stops the script with a clear message instead of
retrying. A token is optional. GITHUB_TOKEN or GH_TOKEN is used when set, is
sent to api.github.com only, and is never printed.

The master copy is tools/github_api.py. tools/sync_shared.py copies it into
each skill, so that every skill folder works on its own.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
USER_AGENT = "open-source-contribution-skills (+https://github.com/Claniel/open-source-contribution-skills)"
REF_RE = re.compile(
    r"^(?:(?:https?://)?(?:www\.)?github\.com/)?([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+?)(?:\.git)?"
    r"(?:(?:#|/(?:issues|pull)/)(\d+))?(?:[/?#].*)?$"
)


class GitHubError(Exception):
    """Anything that stops a script: bad name, network trouble, unexpected answer."""


class NotFound(GitHubError):
    pass


class RateLimited(GitHubError):
    pass


class BudgetSpent(GitHubError):
    pass


def parse_ref(text):
    """'owner/repo', 'owner/repo#12' or a github.com link -> (owner, repo, number or None)."""
    m = REF_RE.match(text.strip())
    if not m or m.group(2) in (".", ".."):
        raise GitHubError(f"not a GitHub repository or issue: {text!r} (use owner/repo or owner/repo#123)")
    return m.group(1), m.group(2), int(m.group(3)) if m.group(3) else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_transport(method, url, headers, body=None, timeout=30):
    """Send one request. Returns (status, headers with lower case names, bytes)."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise GitHubError(f"network problem: {getattr(exc, 'reason', exc)}") from None


class GitHub:
    transport = staticmethod(http_transport)   # tests replace this with recorded answers

    def __init__(self, token=None, budget=30):
        self.token = token if token is not None else (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "")
        self.budget = budget
        self.calls = 0        # requests that count against the API limit
        self.remaining = None
        self._cache = {}

    # plumbing

    def _headers(self, api=True):
        headers = {"User-Agent": USER_AGENT}
        if api:
            headers["Accept"] = "application/vnd.github+json"
            headers["X-GitHub-Api-Version"] = "2022-11-28"
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _send(self, method, url, body=None):
        for _ in range(3):   # follow renames, but only inside the API host
            if self.calls >= self.budget:
                raise BudgetSpent(f"stopped after {self.calls} requests (raise --max-requests to go on)")
            self.calls += 1
            status, headers, data = self.transport(method, url, self._headers(), body)
            if headers.get("x-ratelimit-remaining", "").isdigit() and headers.get("x-ratelimit-resource", "core") == "core":
                self.remaining = int(headers["x-ratelimit-remaining"])
            if status in (301, 302, 307, 308) and headers.get("location", "").startswith(API + "/"):
                url = headers["location"]
                continue
            break
        if status in (403, 429):
            self._check_limit(headers, data)
        if status == 404:
            raise NotFound(f"not found: {url.replace(API, '')}")
        if status == 401:
            raise GitHubError("GitHub rejected the token in GITHUB_TOKEN. Fix or unset it.")
        if status >= 300:
            raise GitHubError(f"GitHub answered {status}: {_message(data)}")
        return headers, data

    def _check_limit(self, headers, data):
        text = _message(data)
        if headers.get("retry-after"):
            raise RateLimited(f"GitHub asks to wait {headers['retry-after']} seconds. Try again after that.")
        if headers.get("x-ratelimit-remaining") == "0":
            hint = "" if self.token else " Set GITHUB_TOKEN (no scopes needed) for a much higher limit."
            wait = _minutes(headers.get("x-ratelimit-reset"))
            kind = headers.get("x-ratelimit-resource", "core")
            raise RateLimited(f"the GitHub {kind} rate limit is used up, it resets in {wait}.{hint}")
        if "rate limit" in text.lower():
            raise RateLimited("GitHub's secondary rate limit was hit. Wait at least a minute.")

    # reading

    def get(self, api_path, **params):
        """GET an API path and return the parsed JSON."""
        return self.get_page(api_path, **params)[0]

    def get_page(self, api_path, **params):
        """GET an API path and return (parsed JSON, {'next': url, 'last': url, ...})."""
        url = api_path if api_path.startswith(API) else API + api_path
        if params:
            url += "?" + urllib.parse.urlencode(sorted(params.items()))
        if url not in self._cache:
            headers, data = self._send("GET", url)
            links = dict((rel, link) for link, rel in re.findall(r'<([^>]+)>;\s*rel="(\w+)"', headers.get("link", "")))
            self._cache[url] = (json.loads(data or b"null"), links)
        return self._cache[url]

    def get_first_and_last(self, api_path, **params):
        """The first page of a list, plus the last page when there are several."""
        params.setdefault("per_page", 100)
        items, links = self.get_page(api_path, **params)
        if "last" in links:
            items = items + self.get_page(links["last"])[0]
        return items, "last" in links and not re.search(r"[?&]page=2(?:&|$)", links["last"])

    def search(self, kind, query, per_page=30):
        """Search issues or commits. Returns (items, total count)."""
        data = self.get(f"/search/{kind}", q=query, per_page=per_page)
        return data.get("items") or [], data.get("total_count") or 0

    def graphql(self, query, **variables):
        """Run a GraphQL query (never a mutation). Needs a token."""
        if not self.token:
            raise GitHubError("GraphQL needs a token")
        body = json.dumps({"query": query, "variables": variables}).encode()
        data = json.loads(self._send("POST", API + "/graphql", body)[1])
        if data.get("errors") and not data.get("data"):
            raise GitHubError("GraphQL: " + str(data["errors"][0].get("message")))
        return data["data"]

    def raw(self, owner, repo, ref, path):
        """Read a file from raw.githubusercontent.com. Costs no API request. None when it is missing."""
        url = f"{RAW}/{owner}/{repo}/{ref}/{urllib.parse.quote(path)}"
        if url not in self._cache:
            status, _, data = self.transport("GET", url, self._headers(api=False), None)
            if status == 429:
                raise RateLimited("raw.githubusercontent.com asks to slow down. Try again in a few minutes.")
            self._cache[url] = data.decode("utf-8", "replace") if status == 200 else None
        return self._cache[url]

    def footer(self):
        left = f", {self.remaining} left in this window" if self.remaining is not None else ""
        return f"{self.calls} API requests used{left}"


def _message(data):
    try:
        return str(json.loads(data).get("message", ""))[:200]
    except (ValueError, AttributeError):
        return ""


def _minutes(reset):
    try:
        minutes = max(1, int((int(reset) - time.time()) / 60) + 1)
    except (TypeError, ValueError):
        return "up to an hour"
    return f"{minutes} minute{'s' if minutes != 1 else ''}"
