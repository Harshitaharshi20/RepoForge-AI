"""Mocked unit tests for GitHub remote resolution and hardened REST client."""

from __future__ import annotations

from email.message import Message
import io
import json
from pathlib import Path
from typing import Any
from typing import Callable
import urllib.error
import urllib.request

import pytest

from repoforge.demand.errors import GitHubAPIError
from repoforge.demand.errors import RateLimitError
from repoforge.demand.errors import RemoteResolutionError
from repoforge.demand.github_client import _SafeGitHubRedirectHandler
from repoforge.demand.github_client import fetch_github_issues_snapshot
from repoforge.demand.github_client import validate_github_api_url
from repoforge.demand.remote import parse_github_remote_url
from repoforge.demand.remote import resolve_github_target


class _FakeResponse:
    def __init__(
        self,
        payload: Any,
        *,
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._body = json.dumps(payload).encode("utf-8")
        self.status = status
        msg = Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        self.headers = msg

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def _make_raw_issue(number: int, title: str, *, is_pr: bool = False) -> dict[str, Any]:
    item: dict[str, Any] = {
        "number": number,
        "title": title,
        "body": f"Feature details for {title}.",
        "html_url": f"https://github.com/acme/demo/issues/{number}",
        "state": "open",
        "labels": [{"name": "enhancement"}],
        "comments": 2,
        "reactions": {"total_count": 3, "+1": 3},
        "created_at": "2026-11-01T10:00:00Z",
        "updated_at": "2026-11-02T12:00:00Z",
    }
    if is_pr:
        item["pull_request"] = {"url": f"https://api.github.com/repos/acme/demo/pulls/{number}"}
    return item


def test_parse_github_remote_urls_and_reject_non_github(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    assert parse_github_remote_url("https://github.com/pallets/click.git") == (
        "pallets",
        "click",
    )
    assert parse_github_remote_url("git@github.com:pallets/click.git") == (
        "pallets",
        "click",
    )
    assert parse_github_remote_url("ssh://git@github.com/pallets/click") == (
        "pallets",
        "click",
    )

    with pytest.raises(RemoteResolutionError, match="non-GitHub"):
        parse_github_remote_url("https://gitlab.com/org/repo.git")

    repo = make_git_repo("no_remote", {"src/pkg/__init__.py": ""})
    with pytest.raises(RemoteResolutionError, match="Failed to read Git remote"):
        resolve_github_target(repo)

    owner, name, _ = resolve_github_target(repo, github_repo_override="acme/demo")
    assert (owner, name) == ("acme", "demo")


def test_pagination_pr_exclusion_and_max_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page1 = [_make_raw_issue(10, "Add flag"), _make_raw_issue(11, "PR item", is_pr=True)]
    page2 = [_make_raw_issue(12, "Add env var"), _make_raw_issue(13, "Fourth item")]
    seen_urls: list[str] = []

    class _FakeOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> _FakeResponse:
            seen_urls.append(req.full_url)
            if "?page=2" in req.full_url or "&page=2" in req.full_url:
                return _FakeResponse(page2)
            return _FakeResponse(
                page1,
                headers={
                    "Link": '<https://api.github.com/repos/acme/demo/issues?page=2>; rel="next"'
                },
            )

    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **kw: _FakeOpener())

    snap = fetch_github_issues_snapshot(
        owner="acme",
        repo="demo",
        remote_url="https://github.com/acme/demo.git",
        state="all",
        max_issues=2,
        max_pages=5,
    )
    assert len(seen_urls) == 2
    assert snap.retrieval.pages_fetched == 2
    assert snap.retrieval.pull_requests_excluded == 1
    assert [item["number"] for item in snap.raw_issues] == [10, 12]

    # Enforce explicit max_pages limit.
    snap_page_cap = fetch_github_issues_snapshot(
        owner="acme",
        repo="demo",
        remote_url="https://github.com/acme/demo.git",
        max_issues=50,
        max_pages=1,
    )
    assert snap_page_cap.retrieval.pages_fetched == 1
    assert [item["number"] for item in snap_page_cap.raw_issues] == [10]


def test_rate_limit_http_errors_and_token_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_token = "ghp_secret_token_do_not_leak_12345"

    # 1. Rate limit 429
    class _RateLimitOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> Any:
            assert req.get_header("Authorization") == f"Bearer {secret_token}"
            hdrs = Message()
            hdrs["X-RateLimit-Remaining"] = "0"
            hdrs["X-RateLimit-Reset"] = "1800000000"
            raise urllib.error.HTTPError(
                req.full_url,
                429,
                "Too Many Requests",
                hdrs,
                io.BytesIO(
                    json.dumps({"message": f"rate limit hit for {secret_token}"}).encode("utf-8")
                ),
            )

    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _RateLimitOpener()
    )
    with pytest.raises(RateLimitError) as exc_info:
        fetch_github_issues_snapshot(
            owner="acme",
            repo="demo",
            remote_url="https://github.com/acme/demo.git",
            token=secret_token,
        )
    assert secret_token not in str(exc_info.value)

    # 2. HTTP 500 error & timeout
    class _Error500Opener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> Any:
            raise urllib.error.HTTPError(
                req.full_url,
                500,
                "Internal Server Error",
                Message(),
                io.BytesIO(b'{"message": "server error"}'),
            )

    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _Error500Opener()
    )
    with pytest.raises(GitHubAPIError, match="HTTP 500"):
        fetch_github_issues_snapshot(
            owner="acme",
            repo="demo",
            remote_url="https://github.com/acme/demo.git",
        )

    class _TimeoutOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> Any:
            raise TimeoutError("timed out")

    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _TimeoutOpener()
    )
    with pytest.raises(GitHubAPIError, match="network/timeout"):
        fetch_github_issues_snapshot(
            owner="acme",
            repo="demo",
            remote_url="https://github.com/acme/demo.git",
        )


def test_pagination_url_and_redirect_credential_guards() -> None:
    with pytest.raises(GitHubAPIError, match="unapproved GitHub API host"):
        validate_github_api_url(
            "https://evil.example.com/repos/acme/demo/issues?page=2",
            owner="acme",
            repo="demo",
        )

    with pytest.raises(GitHubAPIError, match="non-HTTPS"):
        validate_github_api_url(
            "http://api.github.com/repos/acme/demo/issues?page=2",
            owner="acme",
            repo="demo",
        )

    with pytest.raises(GitHubAPIError, match="unexpected GitHub API pagination path"):
        validate_github_api_url(
            "https://api.github.com/user/emails",
            owner="acme",
            repo="demo",
        )

    handler = _SafeGitHubRedirectHandler(
        "api.github.com", frozenset({"api.github.com", "alt.api.github.com"})
    )
    req = urllib.request.Request(
        "https://api.github.com/repos/acme/demo/issues",
        headers={"Authorization": "Bearer ghp_secret"},
    )
    with pytest.raises(GitHubAPIError, match="unapproved host"):
        handler.redirect_request(
            req,
            io.BytesIO(b""),
            302,
            "Found",
            Message(),
            "https://attacker.example.com/steal",
        )

    redirected = handler.redirect_request(
        req,
        io.BytesIO(b""),
        302,
        "Found",
        Message(),
        "https://alt.api.github.com/repos/acme/demo/issues",
    )
    assert redirected is not None
    assert redirected.get_header("Authorization") is None


def test_snapshot_never_contains_github_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_token = "ghp_super_secret_token_987654"
    monkeypatch.setenv("GITHUB_TOKEN", secret_token)

    class _TokenCheckOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> _FakeResponse:
            assert req.get_header("Authorization") == f"Bearer {secret_token}"
            return _FakeResponse([_make_raw_issue(77, "Add shell completion hook")])

    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _TokenCheckOpener()
    )

    snap = fetch_github_issues_snapshot(
        owner="acme",
        repo="demo",
        remote_url="https://github.com/acme/demo.git",
    )
    assert snap.retrieval.authenticated is True
    assert secret_token not in snap.model_dump_json()


def test_incomplete_read_retries_and_converts_to_github_api_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import http.client

    class _AlwaysIncompleteOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> Any:
            raise http.client.IncompleteRead(b"partial")

    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _AlwaysIncompleteOpener()
    )
    monkeypatch.setattr("repoforge.demand.github_client.time.sleep", lambda *_: None)

    with pytest.raises(GitHubAPIError, match="network/timeout error"):
        fetch_github_issues_snapshot(
            owner="acme",
            repo="demo",
            remote_url="https://github.com/acme/demo.git",
        )
