from __future__ import annotations

from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime
import sys
import time
from typing import Any
from urllib import error, parse, request


def build_repository_api_root(repository: str) -> str:
    return f"https://api.github.com/repos/{repository}"


def build_issues_url(
    repository: str,
    *,
    state: str = "all",
    per_page: int = 100,
    page: int = 1,
) -> str:
    query = parse.urlencode({
        "state": state,
        "sort": "created",
        "direction": "desc",
        "per_page": per_page,
        "page": page,
    })
    return f"{build_repository_api_root(repository)}/issues?{query}"


def build_issue_comments_url(
    repository: str,
    issue_number: int,
    *,
    per_page: int = 100,
    page: int = 1,
) -> str:
    query = parse.urlencode({"per_page": per_page, "page": page})
    return f"{build_repository_api_root(repository)}/issues/{issue_number}/comments?{query}"


class GitHubClientProtocol:
    def get_json(self, url: str) -> Any:
        raise NotImplementedError


@dataclass(slots=True)
class GitHubRESTClient(GitHubClientProtocol):
    token: str | None = None
    max_retries: int = 3
    backoff_seconds: float = 1.0
    timeout_seconds: float = 30.0
    user_agent: str = "github-issue-rag-assistant/0.1"

    def get_json(self, url: str) -> Any:
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                return self._get_json_once(url)
            except error.HTTPError as exc:
                last_error = exc
                if not self._should_retry(exc.code) or attempt == self.max_retries:
                    raise
                self._sleep_before_retry(exc.headers, attempt, status_code=exc.code)
            except error.URLError as exc:
                last_error = exc
                if attempt == self.max_retries:
                    raise
                self._sleep_before_retry(None, attempt)

        if last_error is not None:
            raise last_error

        raise RuntimeError("GitHub request failed unexpectedly")

    def _get_json_once(self, url: str) -> Any:
        http_request = request.Request(url)
        http_request.add_header("Accept", "application/vnd.github+json")
        http_request.add_header("User-Agent", self.user_agent)
        if self.token:
            http_request.add_header("Authorization", f"Bearer {self.token}")

        with request.urlopen(http_request, timeout=self.timeout_seconds) as response:
            payload = response.read().decode("utf-8")

        import json

        return json.loads(payload)

    @staticmethod
    def _should_retry(status_code: int) -> bool:
        return status_code in {403, 408, 429, 500, 502, 503, 504}

    def _sleep_before_retry(self, headers: Any, attempt: int, *, status_code: int | None = None) -> None:
        delay = self.backoff_seconds * (2**attempt)
        if headers is not None:
            retry_after = headers.get("Retry-After")
            if retry_after:
                try:
                    retry_delay = float(retry_after)
                except ValueError:
                    try:
                        retry_date = parsedate_to_datetime(retry_after)
                        if retry_date.tzinfo is None:
                            retry_date = retry_date.replace(tzinfo=timezone.utc)
                        retry_delay = retry_date.timestamp() - time.time()
                    except (ValueError, TypeError, OverflowError):
                        print("Invalid GitHub Retry-After header; using exponential backoff.", file=sys.stderr)
                        retry_delay = 0
                delay = max(delay, retry_delay)
            remaining = headers.get("X-RateLimit-Remaining")
            if remaining == "0" or (remaining is None and status_code in {403, 429}):
                try:
                    delay = max(delay, float(headers.get("X-RateLimit-Reset", "")) - time.time() + 1)
                except (ValueError, TypeError):
                    print("Invalid GitHub rate-limit reset header; using available retry delays.", file=sys.stderr)
        print(f"GitHub request failed; retrying in {delay:.1f} seconds.", file=sys.stderr, flush=True)
        time.sleep(delay)
