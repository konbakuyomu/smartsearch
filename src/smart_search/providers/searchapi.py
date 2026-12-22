"""SearchApi Google web search provider (experimental).

Authenticates with Bearer auth via ``SEARCHAPI_API_KEY``:
- Search: ``GET https://www.searchapi.io/api/v1/search?engine=google&q=...``
- Link resolution: ``POST https://www.searchapi.io/api/v1/search?engine=google_resolve``

Google returns at most 10 organic results per page and no longer honours a
result count, so ``num`` is not sent and the list is trimmed locally. Some
links, top results included, are opaque ``google.com/goto?url=`` redirects
that carry a ``link_token``. Unless ``SEARCHAPI_RESOLVE_LINKS=false``, batched
Google Resolve calls swap them for the publisher URLs within a budget of one
timeout (at most 60 seconds); a link that does not resolve, or any resolution
failure, keeps the redirect and never turns a successful search into an error.

Redirects are not followed: every request carries the key in its
``Authorization`` header, and a redirect must not carry it to a host the user
did not configure. A 3xx answer is reported as a provider error instead.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from ..i18n import source_message
from ..provider_errors import ProviderCallError, classify_provider_exception
from .base import BaseSearchProvider

# Google returns at most 10 organic results per page.
MAX_RESULTS = 10
# HTTP 200 with this error means the search ran and found nothing.
NO_RESULTS_ERROR = "Google didn't return any results."
# Upper bound on the time one search may spend resolving redirect links.
RESOLVE_BUDGET_CEILING = 60.0
_MAX_ERROR_LENGTH = 200


def _elapsed_ms(start: float) -> float:
    return round((time.time() - start) * 1000, 2)


def _error_payload(exc: Exception, api_key: str = "") -> dict[str, str]:
    error_type, error = classify_provider_exception(exc, additional_secrets=(api_key,))
    return {"error_type": error_type, "error": error}


def _redirect_error(response: httpx.Response, api_key: str) -> ProviderCallError:
    return ProviderCallError(
        "provider_error",
        source_message(
            'SearchApi returned a redirect (HTTP {0}) to {1}; redirects are not followed. Check the SearchApi API URL.',
            response.status_code,
            response.headers.get("location") or "-",
        ),
        additional_secrets=(api_key,),
    )


def _normalize_search_result(item: dict[str, Any]) -> dict[str, Any] | None:
    url = item.get("link") or ""
    if not isinstance(url, str) or not url:
        return None
    out: dict[str, Any] = {
        "title": item.get("title") or "",
        "url": url,
        "description": item.get("snippet") or "",
        "provider": "searchapi",
    }
    # Google redirect links point at google.com; `domain` names the publisher.
    domain = item.get("domain") or ""
    if isinstance(domain, str) and domain:
        out["source"] = domain
    published = item.get("date") or ""
    if isinstance(published, str) and published:
        out["published_date"] = published
    token = item.get("link_token")
    if isinstance(token, str) and token:
        out["link_token"] = token
    return out


class SearchApiSearchProvider(BaseSearchProvider):
    def __init__(
        self,
        api_url: str,
        api_key: str,
        timeout: float = 30.0,
        verify: bool = True,
        resolve_links: bool = True,
    ):
        super().__init__(api_url, api_key)
        self.timeout = timeout
        self.verify = verify
        self.resolve_links = resolve_links

    def get_provider_name(self) -> str:
        return "searchapi"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}

    async def _resolve_redirects(self, client: httpx.AsyncClient, results: list[dict[str, Any]]) -> None:
        """Swap google.com/goto redirects for publisher URLs, in place.

        One batched Google Resolve call per round. A row returned without
        ``link_token`` is resolved; ``link_token`` with ``error`` will never
        resolve; ``link_token`` alone is not ready and is sent again after the
        top-level ``retry_after``. Stops when the budget runs out or after two
        rounds that resolve nothing new. Any failure keeps the redirects.
        """
        pending = {str(index): row["link_token"] for index, row in enumerate(results) if row.get("link_token")}
        rounds_without_progress = 0
        deadline = time.monotonic() + min(self.timeout, RESOLVE_BUDGET_CEILING)
        while pending and rounds_without_progress < 2:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            try:
                response = await client.post(
                    self.api_url,
                    params={"engine": "google_resolve"},
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={"results": [{"link_token": token, "id": row_id} for row_id, token in pending.items()]},
                    timeout=remaining,
                )
                if response.status_code >= 300:
                    return
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                return
            if not isinstance(payload, dict):
                return
            entries = payload.get("results")
            progressed = False
            for entry in entries if isinstance(entries, list) else []:
                row_id = entry.get("id") if isinstance(entry, dict) else None
                if not isinstance(row_id, str) or row_id not in pending:
                    continue
                if entry.get("link_token"):
                    # With an error it will never resolve; without one it is not ready yet.
                    if entry.get("error"):
                        del pending[row_id]
                    continue
                del pending[row_id]
                link = entry.get("link")
                if isinstance(link, str) and link.startswith(("http://", "https://")):
                    results[int(row_id)]["url"] = link
                    progressed = True
            rounds_without_progress = 0 if progressed else rounds_without_progress + 1
            retry_after = payload.get("retry_after")
            wait = max(0.0, float(retry_after)) if isinstance(retry_after, (int, float)) else 0.0
            if not pending or time.monotonic() + wait >= deadline:
                return
            await asyncio.sleep(wait)

    async def search(self, query: str, max_results: int = 5, ctx=None) -> str:
        start = time.time()
        if not self.api_key:
            return json.dumps(
                {
                    "ok": False,
                    "provider": "searchapi",
                    "error_type": "config_error",
                    "error": source_message("SEARCHAPI_API_KEY is not configured."),
                    "elapsed_ms": _elapsed_ms(start),
                },
                ensure_ascii=False,
                indent=2,
            )
        limit = min(max(1, int(max_results)), MAX_RESULTS)
        timeout = httpx.Timeout(connect=6.0, read=self.timeout, write=10.0, pool=None)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, verify=self.verify) as client:
                response = await client.get(
                    self.api_url, params={"engine": "google", "q": query}, headers=self._headers()
                )
                if 300 <= response.status_code < 400:
                    raise _redirect_error(response, self.api_key)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise ProviderCallError(
                        "parse_error",
                        source_message("SearchApi search response is not a JSON object"),
                    )
                error = payload.get("error")
                message = error.strip() if isinstance(error, str) else str(error or "")
                if message and message != NO_RESULTS_ERROR:
                    raise ProviderCallError(
                        "provider_error",
                        source_message("SearchApi search failed: {0}", message[:_MAX_ERROR_LENGTH]),
                        additional_secrets=(self.api_key,),
                    )
                items = payload.get("organic_results")
                # Zero results: the no-results error, or a completed search (it has
                # search_metadata) without organic_results. Anything else is not an answer.
                if items is None and (message or payload.get("search_metadata")):
                    items = []
                if not isinstance(items, list):
                    raise ProviderCallError(
                        "parse_error",
                        source_message("SearchApi search response has malformed organic_results"),
                    )
                normalized: list[dict[str, Any]] = []
                for item in items:
                    row = _normalize_search_result(item) if isinstance(item, dict) else None
                    if row:
                        normalized.append(row)
                    if len(normalized) >= limit:
                        break
                if items and not normalized:
                    raise ProviderCallError(
                        "parse_error",
                        source_message("SearchApi search response has malformed organic_results"),
                    )
                if self.resolve_links:
                    await self._resolve_redirects(client, normalized)
            for row in normalized:
                row.pop("link_token", None)
            output: dict[str, Any] = {
                "ok": True,
                "provider": "searchapi",
                "query": query,
                "results": normalized,
                "total_results": len(normalized),
                "elapsed_ms": _elapsed_ms(start),
            }
        except Exception as exc:
            error_info = _error_payload(exc, self.api_key)
            output = {
                "ok": False,
                "provider": "searchapi",
                "query": query,
                "error_type": error_info["error_type"],
                "error": error_info["error"],
                "elapsed_ms": _elapsed_ms(start),
            }
        return json.dumps(output, ensure_ascii=False, indent=2)
