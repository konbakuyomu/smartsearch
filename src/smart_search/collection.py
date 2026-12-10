"""One explicit round of link discovery, with no routing, page reads or synthesis."""

from __future__ import annotations

import asyncio
import time
from dataclasses import replace
from itertools import zip_longest
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from .i18n import source_message
from .jev import JevClient
from .jev_search import ChannelExecutor, available_channels


def _link_key(url: str) -> str:
    """Compare links conservatively. The caller keeps the original URL for retrieval."""
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url) or "\\" in url:
        return ""
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            return ""
        host = parts.hostname
        if ":" in host:
            host = f"[{host}]"
        if parts.port is not None and (parts.scheme, parts.port) not in {("https", 443), ("http", 80)}:
            host += f":{parts.port}"
    except ValueError:
        return ""
    fields = []
    for field in parts.query.split("&"):
        name = unquote_plus(field.partition("=")[0]).lower()
        if not name.startswith("utm_") and name not in {"fbclid", "gclid", "msclkid"}:
            fields.append(field)
    # Fragments can be client-side routes. Preserve them, query order and path case.
    return urlunsplit((parts.scheme, host, parts.path or "/", "&".join(fields), parts.fragment))


def _merge(groups: list[list[dict]]) -> list[dict]:
    # Round-robin in requested order, independent of which provider finished first.
    links = {}
    for row in zip_longest(*groups):
        for item in row:
            if item is None:
                continue
            link = links.setdefault(item["key"], {"url": item["url"], "title": "", "found_by": [], "read": False})
            if item["provider"] not in link["found_by"]:
                link["found_by"].append(item["provider"])
            if not link["title"] and item.get("title"):
                link["title"] = item["title"]
            if not link.get("published_date") and item.get("published_date"):
                link["published_date"] = item["published_date"]
    return list(links.values())


def _supported(profile: dict, name: str) -> bool:
    # Context7 reads documentation. Other model protocols lack a verified web call.
    return not profile.get("explicit_only") and (
        name in {"exa", "anysearch", "openai-compatible"}
        or "web_search" in (profile.get("capabilities") or [profile.get("capability")])
    )


async def collect(query: str, *, providers: str, timeout_seconds: float | None = None) -> dict:
    from . import service as svc

    start = time.time()
    result = dict(ok=False, query=query, sources=[], sources_count=0, read_count=0,
                  provider_attempts=[], providers_used=[], degraded=False, partial_success=False)
    names = list(dict.fromkeys(p.strip().lower() for p in providers.split(",")))
    try:
        if not query.strip():
            raise ValueError(source_message("Search question must not be empty"))
        if any(not _supported(svc.PROVIDER_PROFILES.get(p, {}), p) for p in names):
            raise ValueError(source_message("Specify link search providers for collect, for example --providers exa,tavily."))
        budget = svc.SearchBudget(svc._resolve_search_timeout(timeout_seconds))
        inventory = available_channels(svc, query, [], ",".join(names), include_cooldown=True)
        channels = {c["provider"]: c for c in inventory if c["operation"] == "search"}
        # Reuse the executor without sending the question to a routing or judging model.
        settings = replace(svc.config.jev_settings(), api_key="")
        client = JevClient(settings, budget.deadline, verify=svc.config.ssl_verify_enabled)
        executor = ChannelExecutor(svc, client, fallback="off", count=min(settings.results_per_channel, 20))
    except ValueError as exc:
        return {**result, "error_type": "parameter_error", "error": exc.args[0]}

    async def run(name: str) -> tuple[dict, list]:
        started = time.time()
        channel = channels.get(name)
        if not channel:
            return svc._attempt(svc.PROVIDER_PROFILES[name]["capability"], name, "skipped", started,
                                error_type="config_error", error=source_message("No enabled configured channels match this question and --providers")), []
        capability = channel["capability"]
        health = svc._provider_health_status(name)
        if health.get("state") == "cooldown":
            return svc._attempt(capability, name, "skipped", started, error_type=health.get("error_type") or "provider_error",
                                error=health.get("error") or source_message("Provider is on cooldown"),
                                extra=svc._cooldown_attempt_extra(health)), []
        extra = {}
        try:
            if name == "openai-compatible" and not svc.config.openai_compatible_tools:
                return svc._attempt(capability, name, "skipped", started, error_type="config_error",
                                    error=source_message("collect requires Responses web search tools for openai-compatible.")), []
            remaining = budget.remaining_seconds()
            if not remaining:
                return svc._attempt(capability, name, "skipped", started, error_type="timeout",
                                    error=source_message("Search deadline exhausted")), []
            items = await asyncio.wait_for(executor.execute(channel, query), remaining)
            if name == "openai-compatible":
                model = executor.model_results[channel["id"]]
                verified = any(a.get("status") == "ok" and a.get("model") == model.get("model")
                               and a.get("web_search_verified") is True for a in model["attempts"])
                extra = {"model": model.get("model", ""), "web_search_verified": verified}
                if not verified:
                    return svc._attempt(capability, name, "error", started, error_type="evidence_error",
                                        error=source_message("No completed web search call was observed."), extra=extra), []
            links = [{**item, "key": key} for item in items if (key := _link_key(item.get("url")))]
        except ValueError as exc:
            return svc._attempt(capability, name, "error", started, error_type="parameter_error",
                                error=svc.sanitize_provider_error_message(exc)), []
        except Exception as exc:
            return svc._attempt_with_health(capability, name, started, exc), []
        status = "ok" if links else "empty"
        svc._record_provider_result(name, status)
        return svc._attempt(capability, name, status, started, result_count=len(links), extra=extra), links

    outcomes = await asyncio.gather(*(run(name) for name in names))
    attempts = [attempt for attempt, _ in outcomes]
    links = _merge([items for _, items in outcomes])
    used = [a["provider"] for a in attempts if a["status"] == "ok"]
    degraded = len(used) != len(names)
    result.update(ok=bool(links), sources=links, sources_count=len(links), elapsed_ms=svc._elapsed_ms(start),
                  providers_used=used, provider_attempts=attempts, provider_notices=svc._provider_notices(attempts),
                  degraded=degraded, partial_success=bool(links) and degraded)
    if not links:
        failure = next((a for a in attempts if a["status"] == "error"), attempts[0])
        result.update(error_type=failure["error_type"] or "evidence_error",
                      error=failure["error"] or source_message("No usable source links were returned."))
    return result
