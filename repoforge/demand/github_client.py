"""Hardened stdlib GitHub REST API client supporting Issues and Search API modes."""

from __future__ import annotations

from datetime import datetime
from datetime import timezone
import http.client
import json
import os
import re
import time
from typing import Any
from typing import Literal
import urllib.error
import urllib.parse
import urllib.request

from repoforge.demand.errors import GitHubAPIError
from repoforge.demand.errors import RateLimitError
from repoforge.demand.models import CollectionMode
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint

ALLOWED_GITHUB_API_HOSTS = frozenset({"api.github.com"})
DEFAULT_GITHUB_API_BASE = "https://api.github.com"
_DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_SEARCH_RESULTS = 1000
_LINK_NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel="next"')
_BEARER_RE = re.compile(r"Bearer\s+\S+", re.IGNORECASE)


def redact_secret(text: str, token: str | None) -> str:
    """Scrub authentication tokens and Bearer headers from logs or error text."""
    cleaned = _BEARER_RE.sub("Bearer [REDACTED]", text)
    if token:
        cleaned = cleaned.replace(token, "[REDACTED]")
    return cleaned


def build_search_query(
    *,
    owner: str,
    repo: str,
    state: Literal["open", "closed", "all"] = "open",
) -> str:
    """Build a strictly repo-bound `is:issue` GitHub Search query string."""
    parts = [f"repo:{owner}/{repo}", "is:issue"]
    if state == "open":
        parts.append("is:open")
    elif state == "closed":
        parts.append("is:closed")
    return " ".join(parts)


def validate_search_query(
    query: str,
    *,
    owner: str,
    repo: str,
    expected_state: Literal["open", "closed", "all"] | None = None,
) -> None:
    """Validate parsed Search API `q` tokens for strict repo binding and safe qualifiers."""
    if not query or any(ch in query for ch in ('"', "'", "(", ")")):
        raise GitHubAPIError("Malformed or disallowed characters in GitHub search query.")

    raw_tokens = query.split()
    tokens = [tok.lower() for tok in raw_tokens if tok.strip()]
    if not tokens:
        raise GitHubAPIError("Empty GitHub search query.")

    if "or" in tokens:
        raise GitHubAPIError("Disallowed boolean 'OR' operator in GitHub search query.")

    expected_repo_qual = f"repo:{owner.lower()}/{repo.lower()}"
    repo_quals = [t for t in tokens if t.startswith("repo:") or t.startswith("-repo:")]
    if repo_quals != [expected_repo_qual]:
        raise GitHubAPIError(
            f"Search query repository qualifier mismatch: expected strictly "
            f"'{expected_repo_qual}', got {repo_quals}."
        )

    for forbidden_prefix in ("org:", "user:", "-org:", "-user:", "-is:", "-type:", "type:pr", "is:pr"):
        if any(t == forbidden_prefix or t.startswith(forbidden_prefix) for t in tokens):
            raise GitHubAPIError(
                f"Disallowed or conflicting qualifier '{forbidden_prefix}' in GitHub search query."
            )

    if "is:issue" not in tokens:
        raise GitHubAPIError("Search query must include 'is:issue'.")

    has_open = "is:open" in tokens
    has_closed = "is:closed" in tokens
    if has_open and has_closed:
        raise GitHubAPIError("Conflicting 'is:open' and 'is:closed' qualifiers in search query.")

    if expected_state == "open" and (not has_open or has_closed):
        raise GitHubAPIError("Search query state qualifier must match expected state 'open'.")
    if expected_state == "closed" and (not has_closed or has_open):
        raise GitHubAPIError("Search query state qualifier must match expected state 'closed'.")
    if expected_state == "all" and (has_open or has_closed):
        raise GitHubAPIError("Search query must not restrict state when expected state is 'all'.")

    allowed_tokens = {expected_repo_qual, "is:issue", "is:open", "is:closed"}
    unexpected = [t for t in tokens if t not in allowed_tokens]
    if unexpected:
        raise GitHubAPIError(
            f"Unexpected qualifiers in GitHub search query: {unexpected}."
        )


def validate_github_api_url(
    url: str,
    *,
    owner: str,
    repo: str,
    collection_mode: CollectionMode = "issues",
    expected_state: Literal["open", "closed", "all"] | None = None,
    allowed_hosts: frozenset[str] = ALLOWED_GITHUB_API_HOSTS,
) -> str:
    """Validate that a pagination or API URL targets an approved host, path, and query."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https":
        raise GitHubAPIError(
            f"Refusing non-HTTPS GitHub API URL scheme '{parsed.scheme}'."
        )
    if host not in allowed_hosts:
        raise GitHubAPIError(
            f"Refusing unapproved GitHub API host '{host}'."
        )

    lower_path = parsed.path.lower()
    try:
        qs = urllib.parse.parse_qs(parsed.query, strict_parsing=bool(parsed.query))
    except ValueError as exc:
        raise GitHubAPIError(f"Malformed GitHub API query parameters: {exc}") from exc

    if "per_page" in qs:
        try:
            pp = int(qs["per_page"][0])
            if len(qs["per_page"]) != 1 or not (1 <= pp <= 100):
                raise ValueError
        except ValueError as exc:
            raise GitHubAPIError("Invalid 'per_page' parameter in GitHub API URL.") from exc

    if "page" in qs:
        try:
            pg = int(qs["page"][0])
            if len(qs["page"]) != 1 or pg < 1:
                raise ValueError
        except ValueError as exc:
            raise GitHubAPIError("Invalid 'page' parameter in GitHub API URL.") from exc

    if collection_mode == "search":
        if lower_path != "/search/issues":
            raise GitHubAPIError(
                f"Refusing unexpected GitHub Search API path '{parsed.path}'."
            )
        q_vals = qs.get("q", [])
        if len(q_vals) != 1:
            raise GitHubAPIError("Search API URL must contain a single 'q' parameter.")
        validate_search_query(
            q_vals[0],
            owner=owner,
            repo=repo,
            expected_state=expected_state,
        )
        return url

    expected_prefix = f"/repos/{owner.lower()}/{repo.lower()}/issues"
    alt_prefix = "/repositories/"
    if not (
        lower_path == expected_prefix
        or lower_path.startswith(expected_prefix + "/")
        or (lower_path.startswith(alt_prefix) and lower_path.endswith("/issues"))
    ):
        raise GitHubAPIError(
            f"Refusing unexpected GitHub API pagination path '{parsed.path}'."
        )
    return url


class _SafeGitHubRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject redirects to unapproved hosts and strip Authorization on host changes."""

    def __init__(self, initial_host: str, allowed_hosts: frozenset[str]) -> None:
        super().__init__()
        self._initial_host = initial_host.lower()
        self._allowed_hosts = allowed_hosts

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        parsed = urllib.parse.urlparse(newurl)
        target_host = (parsed.hostname or "").lower()
        if parsed.scheme.lower() != "https" or target_host not in self._allowed_hosts:
            raise GitHubAPIError(
                f"Refusing HTTP redirect to unapproved host '{target_host}' (scheme '{parsed.scheme}')."
            )
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and target_host != self._initial_host:
            redirected.remove_header("Authorization")
        return redirected


def _parse_next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    match = _LINK_NEXT_RE.search(link_header)
    return match.group(1) if match else None


def _build_error_detail(exc: urllib.error.HTTPError, token: str | None) -> str:
    try:
        raw_body = exc.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw_body)
        if isinstance(parsed, dict) and parsed.get("message"):
            return redact_secret(str(parsed["message"]), token)
        return redact_secret(raw_body[:200], token)
    except Exception:
        return redact_secret(str(exc.reason), token)


def fetch_github_issues_snapshot(
    *,
    owner: str,
    repo: str,
    remote_url: str,
    collection_mode: CollectionMode = "issues",
    state: Literal["open", "closed", "all"] = "open",
    max_issues: int = 100,
    max_pages: int = 5,
    token: str | None = None,
    api_base_url: str = DEFAULT_GITHUB_API_BASE,
    timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    allowed_hosts: frozenset[str] = ALLOWED_GITHUB_API_HOSTS,
) -> GitHubSnapshot:
    """Collect bounded GitHub issues (excluding PRs) via Issues or Search REST API."""
    if max_issues < 1:
        raise GitHubAPIError("--max-issues must be >= 1.")
    if max_pages < 1:
        raise GitHubAPIError("--max-pages must be >= 1.")

    resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    resolved_token = resolved_token.strip() if resolved_token else None

    base_parsed = urllib.parse.urlparse(api_base_url)
    base_host = (base_parsed.hostname or "").lower()
    if base_parsed.scheme.lower() != "https" or base_host not in allowed_hosts:
        raise GitHubAPIError(
            f"Refusing unapproved GitHub API base URL '{api_base_url}'."
        )

    per_page = min(100, max_issues)
    if collection_mode == "search":
        search_q = build_search_query(owner=owner, repo=repo, state=state)
        query = urllib.parse.urlencode(
            {
                "q": search_q,
                "sort": "created",
                "order": "desc",
                "per_page": str(per_page),
                "page": "1",
            }
        )
        next_url: str | None = f"{api_base_url.rstrip('/')}/search/issues?{query}"
    else:
        query = urllib.parse.urlencode(
            {
                "state": state,
                "per_page": str(per_page),
                "sort": "created",
                "direction": "desc",
            }
        )
        next_url = f"{api_base_url.rstrip('/')}/repos/{owner}/{repo}/issues?{query}"

    opener = urllib.request.build_opener(
        _SafeGitHubRedirectHandler(base_host, allowed_hosts)
    )

    raw_issues: list[dict[str, Any]] = []
    seen_numbers: set[int] = set()
    pages_fetched = 0
    raw_items_received = 0
    pull_requests_excluded = 0
    search_total_count: int | None = None
    search_incomplete_results = False

    while next_url is not None and pages_fetched < max_pages and len(raw_issues) < max_issues:
        if collection_mode == "search" and (pages_fetched * per_page) >= MAX_SEARCH_RESULTS:
            break

        validate_github_api_url(
            next_url,
            owner=owner,
            repo=repo,
            collection_mode=collection_mode,
            expected_state=state,
            allowed_hosts=allowed_hosts,
        )
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "RepoForge-AI-Demand/1.0",
        }
        if resolved_token:
            headers["Authorization"] = f"Bearer {resolved_token}"

        request = urllib.request.Request(next_url, headers=headers, method="GET")
        body_bytes = b""
        resp_headers = None
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            try:
                with opener.open(request, timeout=timeout) as response:
                    status_code = getattr(response, "status", 200)
                    if status_code >= 400:
                        raise GitHubAPIError(
                            f"GitHub API returned unexpected status {status_code}."
                        )
                    resp_headers = response.headers
                    body_bytes = response.read()
                break
            except urllib.error.HTTPError as exc:
                detail = _build_error_detail(exc, resolved_token)
                remaining = exc.headers.get("X-RateLimit-Remaining") if exc.headers else None
                reset_at = exc.headers.get("X-RateLimit-Reset") if exc.headers else None
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if exc.code == 429 or (exc.code == 403 and (remaining == "0" or "rate limit" in detail.lower())):
                    extra = []
                    if reset_at:
                        extra.append(f"reset={reset_at}")
                    if retry_after:
                        extra.append(f"retry_after={retry_after}s")
                    hint = f" ({', '.join(extra)})" if extra else ""
                    raise RateLimitError(
                        f"GitHub API rate limit exceeded (HTTP {exc.code}){hint}: {detail}"
                    ) from exc
                raise GitHubAPIError(
                    f"GitHub API HTTP {exc.code} for '{owner}/{repo}': {detail}"
                ) from exc
            except (
                http.client.HTTPException,
                urllib.error.URLError,
                TimeoutError,
                OSError,
            ) as exc:
                if attempt < max_attempts and isinstance(exc, http.client.IncompleteRead):
                    time.sleep(0.5 * attempt)
                    continue
                safe_msg = redact_secret(str(exc), resolved_token)
                raise GitHubAPIError(
                    f"GitHub API network/timeout error for '{owner}/{repo}': {safe_msg}"
                ) from exc

        try:
            payload_obj = json.loads(body_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GitHubAPIError(
                f"Failed to decode GitHub API JSON response: {exc}"
            ) from exc

        if collection_mode == "search":
            if not isinstance(payload_obj, dict) or not isinstance(
                payload_obj.get("items"), list
            ):
                raise GitHubAPIError(
                    "Unexpected GitHub Search API payload: expected JSON object with 'items' array."
                )
            total_val = payload_obj.get("total_count")
            if isinstance(total_val, int):
                search_total_count = total_val
            if payload_obj.get("incomplete_results") is True:
                search_incomplete_results = True
            page_items = payload_obj["items"]
        else:
            if not isinstance(payload_obj, list):
                raise GitHubAPIError(
                    "Unexpected GitHub API response payload: expected JSON array of issues."
                )
            page_items = payload_obj

        pages_fetched += 1
        if not page_items:
            break

        for item in page_items:
            if not isinstance(item, dict):
                continue
            raw_items_received += 1
            if "pull_request" in item:
                pull_requests_excluded += 1
                continue
            num_val = item.get("number")
            if isinstance(num_val, int) and not isinstance(num_val, bool):
                if num_val in seen_numbers:
                    continue
                seen_numbers.add(num_val)
            raw_issues.append(item)
            if len(raw_issues) >= max_issues:
                break

        link_val = resp_headers.get("Link") if resp_headers else None
        next_url = _parse_next_link(link_val)

    raw_issues.sort(key=lambda item: int(item.get("number", 0)))
    fingerprint = compute_snapshot_fingerprint(owner, repo, raw_issues)
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return GitHubSnapshot(
        owner=owner,
        repo=repo,
        remote_url=remote_url,
        snapshot_fingerprint=fingerprint,
        retrieval=RetrievalMetadata(
            retrieved_at=retrieved_at,
            api_base_url=api_base_url,
            collection_mode=collection_mode,
            state_filter=state,
            max_issues=max_issues,
            max_pages=max_pages,
            pages_fetched=pages_fetched,
            raw_items_received=raw_items_received,
            pull_requests_excluded=pull_requests_excluded,
            authenticated=bool(resolved_token),
            search_total_count=search_total_count,
            search_incomplete_results=search_incomplete_results,
        ),
        raw_issues=raw_issues,
    )
