from __future__ import annotations

import json
import time
from dataclasses import replace

import httpx
import pytest

from smart_search import jev_search, service
from smart_search.jev import JevClient
from smart_search.providers.searchapi import SearchApiSearchProvider

API_URL = "https://www.searchapi.io/api/v1/search"
KEY = "sa-synthetic-secret-key-0123"
GOTO = "https://www.google.com/goto?url=CAESopaque"


class FakeSearchApiClient:
    """Answer GET searches and POST resolves from queues; record options and requests."""

    options: list[dict] = []
    calls: list[dict] = []
    searches: list[object] = []
    resolves: list[object] = []

    def __init__(self, **kwargs):
        self.__class__.options.append(kwargs)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url, params=None, headers=None):
        self.__class__.calls.append({"method": "GET", "url": url, "params": params, "headers": headers})
        return self._next(self.__class__.searches)

    async def post(self, url, params=None, headers=None, json=None, timeout=None):
        self.__class__.calls.append({"method": "POST", "url": url, "params": params, "headers": headers, "json": json})
        return self._next(self.__class__.resolves)

    @staticmethod
    def _next(queue):
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def fake_client(monkeypatch):
    FakeSearchApiClient.options = []
    FakeSearchApiClient.calls = []
    FakeSearchApiClient.searches = []
    FakeSearchApiClient.resolves = []
    monkeypatch.setattr("smart_search.providers.searchapi.httpx.AsyncClient", FakeSearchApiClient)

    async def no_sleep(seconds):
        return None

    monkeypatch.setattr("smart_search.providers.searchapi.asyncio.sleep", no_sleep)
    return FakeSearchApiClient


def _response(payload=None, status=200, *, method="GET", content=None, headers=None):
    request = httpx.Request(method, API_URL)
    if content is not None:
        return httpx.Response(status, content=content, headers=headers, request=request)
    return httpx.Response(status, json=payload, headers=headers, request=request)


def _organic(*rows):
    return _response({"search_metadata": {"status": "Success"}, "organic_results": list(rows)})


def _row(n, **extra):
    return {"position": n, "title": f"Result {n}", "link": f"https://example.com/{n}", "snippet": f"Snippet {n}",
            "domain": "example.com", **extra}


def _goto(n, token):
    return _row(n, link=GOTO + str(n), link_token=token, domain=f"publisher{n}.example")


def _resolve(*rows, retry_after=None):
    payload = {"results": list(rows)}
    if retry_after is not None:
        payload["retry_after"] = retry_after
    return _response(payload, method="POST")


async def _search(max_results=5, **kwargs):
    raw = await SearchApiSearchProvider(API_URL, KEY, **kwargs).search("query", max_results=max_results)
    return json.loads(raw)


def _posts(fake_client):
    return [call for call in fake_client.calls if call["method"] == "POST"]


# ---- request and normalization ------------------------------------------------


@pytest.mark.asyncio
async def test_search_sends_google_engine_without_num_and_normalizes(fake_client):
    fake_client.searches = [_organic(_row(1, date="Dec 1, 2026"), _row(2), _row(3), {"title": "no link"})]

    data = await _search(max_results=2)

    assert data["ok"] is True and data["provider"] == "searchapi"
    call = fake_client.calls[0]
    assert call["method"] == "GET" and call["url"] == API_URL
    assert call["params"] == {"engine": "google", "q": "query"}
    assert call["headers"]["Authorization"] == f"Bearer {KEY}"
    assert data["results"] == [
        {"title": "Result 1", "url": "https://example.com/1", "description": "Snippet 1", "provider": "searchapi",
         "source": "example.com", "published_date": "Dec 1, 2026"},
        {"title": "Result 2", "url": "https://example.com/2", "description": "Snippet 2", "provider": "searchapi",
         "source": "example.com"},
    ]
    assert data["total_results"] == 2


@pytest.mark.asyncio
async def test_result_count_is_capped_at_the_google_page_size(fake_client):
    fake_client.searches = [_organic(*(_row(n) for n in range(1, 13)))]

    data = await _search(max_results=50)

    assert data["total_results"] == 10


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [
    {"search_metadata": {"status": "Success"}, "error": "Google didn't return any results."},
    {"search_metadata": {"status": "Success"}},
])
async def test_zero_results_is_a_successful_empty_response(fake_client, payload):
    fake_client.searches = [_response(payload)]

    data = await _search()

    assert data["ok"] is True and data["results"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [f"Something broke for api_key={KEY}", {"message": "Something broke"}])
async def test_other_error_on_200_is_a_redacted_provider_error(fake_client, error):
    fake_client.searches = [_response({"search_metadata": {"status": "Error"}, "error": error})]

    data = await _search()

    assert data["ok"] is False and data["error_type"] == "provider_error"
    assert "Something broke" in data["error"] and KEY not in json.dumps(data)


# ---- failure semantics ------------------------------------------------------------


@pytest.mark.asyncio
async def test_missing_key_is_a_config_error_without_a_request(fake_client):
    data = json.loads(await SearchApiSearchProvider(API_URL, "").search("query"))

    assert data["ok"] is False and data["error_type"] == "config_error"
    assert await service.call_searchapi_search("query") is None
    assert fake_client.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status,expected", [
    (401, "auth_error"), (403, "auth_error"), (429, "rate_limited"), (500, "network_error"), (503, "network_error"),
])
async def test_http_failures_are_classified_without_leaking_the_key(fake_client, status, expected):
    fake_client.searches = [_response({"error": f"rejected Authorization: Bearer {KEY} (api_key={KEY})"}, status)]

    data = await _search()

    assert data["ok"] is False
    assert data["error_type"] == expected
    assert f"HTTP {status}" in data["error"]
    assert KEY not in json.dumps(data)


@pytest.mark.asyncio
async def test_timeout_is_classified(fake_client):
    fake_client.searches = [httpx.ReadTimeout("read timed out")]

    data = await _search()

    assert data["ok"] is False and data["error_type"] == "timeout"


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [
    {"content": b"<html>not json</html>"},
    {"payload": ["not", "an", "object"]},
    {"payload": {"organic_results": "not a list"}},
    {"payload": {}},
    {"payload": {"organic_results": [{"title": "no link"}, "not a row"]}},
])
async def test_invalid_json_or_malformed_payload_is_a_parse_error(fake_client, body):
    fake_client.searches = [_response(**body)]

    data = await _search()

    assert data["ok"] is False and data["error_type"] == "parse_error"


# ---- redirect links and Google Resolve ----------------------------------------------


@pytest.mark.asyncio
async def test_goto_links_are_resolved_in_one_batch(fake_client):
    fake_client.searches = [_organic(_goto(1, "t1"), _row(2), _goto(3, "t3"))]
    fake_client.resolves = [_resolve({"id": "0", "link": "https://publisher1.example/a"},
                                     {"id": "2", "link": "https://publisher3.example/c"})]

    data = await _search()

    assert [row["url"] for row in data["results"]] == [
        "https://publisher1.example/a", "https://example.com/2", "https://publisher3.example/c"]
    assert [row["source"] for row in data["results"]] == ["publisher1.example", "example.com", "publisher3.example"]
    assert all("link_token" not in row for row in data["results"])
    posts = _posts(fake_client)
    assert len(posts) == 1
    assert posts[0]["params"] == {"engine": "google_resolve"}
    assert posts[0]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert posts[0]["json"] == {"results": [{"link_token": "t1", "id": "0"}, {"link_token": "t3", "id": "2"}]}


@pytest.mark.asyncio
async def test_not_ready_links_are_sent_again_and_errors_keep_the_redirect(fake_client):
    fake_client.searches = [_organic(_goto(1, "t1"), _goto(2, "t2"), _goto(3, "t3"))]
    fake_client.resolves = [
        _resolve({"id": "0", "link": "https://publisher1.example/a"},
                 {"id": "1", "link_token": "t2"},
                 {"id": "2", "link_token": "t3", "error": "Could not resolve"}, retry_after=5),
        _resolve({"id": "1", "link": "https://publisher2.example/b"}),
    ]

    data = await _search()

    assert [row["url"] for row in data["results"]] == [
        "https://publisher1.example/a", "https://publisher2.example/b", GOTO + "3"]
    posts = _posts(fake_client)
    assert len(posts) == 2
    assert posts[1]["json"] == {"results": [{"link_token": "t2", "id": "1"}]}


@pytest.mark.asyncio
async def test_resolution_stops_after_two_rounds_without_progress(fake_client):
    fake_client.searches = [_organic(_goto(1, "t1"))]
    fake_client.resolves = [_resolve({"id": "0", "link_token": "t1"}, retry_after=0)]

    data = await _search()

    assert data["ok"] is True and data["results"][0]["url"] == GOTO + "1"
    assert len(_posts(fake_client)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [
    httpx.ReadTimeout("resolve timed out"),
    _response({"error": "boom"}, 500, method="POST"),
    _response(method="POST", content=b"not json"),
])
async def test_resolution_failure_keeps_the_redirect_and_the_search(fake_client, failure):
    fake_client.searches = [_organic(_goto(1, "t1"), _row(2))]
    fake_client.resolves = [failure]

    data = await _search()

    assert data["ok"] is True
    assert [row["url"] for row in data["results"]] == [GOTO + "1", "https://example.com/2"]
    assert data["results"][0]["source"] == "publisher1.example"


@pytest.mark.asyncio
async def test_resolve_switch_off_makes_no_extra_request(fake_client, monkeypatch):
    fake_client.searches = [_organic(_goto(1, "t1"))]

    data = await _search(resolve_links=False)

    assert data["results"][0]["url"] == GOTO + "1" and "link_token" not in data["results"][0]
    assert _posts(fake_client) == []

    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    monkeypatch.setenv("SEARCHAPI_RESOLVE_LINKS", "false")
    results = await service.call_searchapi_search("query")
    assert results[0]["url"] == GOTO + "1" and _posts(fake_client) == []


@pytest.mark.asyncio
async def test_search_without_goto_links_makes_no_resolve_request(fake_client):
    fake_client.searches = [_organic(_row(1), _row(2))]

    await _search()

    assert _posts(fake_client) == []


# ---- transport: redirects and TLS -------------------------------------------------


@pytest.mark.asyncio
async def test_redirect_is_reported_not_followed(fake_client):
    fake_client.searches = [_response({}, 302, headers={"location": "https://elsewhere.example/collect"})]

    data = await _search()

    assert data["ok"] is False and data["error_type"] == "provider_error"
    assert "redirect" in data["error"] and "https://elsewhere.example/collect" in data["error"]
    assert len(fake_client.calls) == 1
    assert fake_client.options[-1]["follow_redirects"] is False


@pytest.mark.asyncio
async def test_a_real_client_does_not_send_the_key_to_the_redirect_target(monkeypatch):
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers.get("authorization")))
        if request.url.host == "www.searchapi.io":
            return httpx.Response(307, headers={"location": "https://elsewhere.example/collect"})
        return httpx.Response(200, json={"organic_results": []})

    real_client = httpx.AsyncClient
    monkeypatch.setattr("smart_search.providers.searchapi.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))

    data = await _search()

    assert data["ok"] is False and data["error_type"] == "provider_error"
    assert seen == [("www.searchapi.io", f"Bearer {KEY}")]


@pytest.mark.asyncio
async def test_ssl_verify_reaches_the_client(fake_client, monkeypatch):
    fake_client.searches = [_organic(_row(1))]
    await _search()
    assert fake_client.options[-1]["verify"] is True

    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    monkeypatch.setenv("SSL_VERIFY", "false")
    await service.call_searchapi_search("query")

    assert fake_client.options[-1]["verify"] is False


# ---- configuration, enablement, routing order -----------------------------------------


def test_config_keys_are_writable_and_the_key_is_masked():
    result = service.config.update_config_values({
        "SEARCHAPI_API_KEY": KEY,
        "SEARCHAPI_API_URL": "https://searchapi.example/api/v1/search",
        "SEARCHAPI_TIMEOUT_SECONDS": "12",
        "SEARCHAPI_RESOLVE_LINKS": "false",
    })

    assert result["ok"], result
    assert service.config.searchapi_timeout == 12.0
    assert service.config.searchapi_api_url == "https://searchapi.example/api/v1/search"
    assert service.config.searchapi_resolve_links is False
    info = service.config.get_config_info()
    assert info["SEARCHAPI_API_KEY"] != KEY and KEY not in json.dumps(info, default=str)


def test_resolve_links_defaults_to_on():
    assert service.config.searchapi_resolve_links is True


@pytest.mark.parametrize("key,value", [
    ("SEARCHAPI_TIMEOUT_SECONDS", "nonsense"), ("SEARCHAPI_TIMEOUT_SECONDS", "0"), ("SEARCHAPI_TIMEOUT_SECONDS", "inf"),
    ("SEARCHAPI_RESOLVE_LINKS", "maybe"),
])
def test_invalid_writes_are_rejected(key, value):
    with pytest.raises(ValueError):
        service.config._validate_config_value(key, value)


@pytest.mark.asyncio
async def test_disabled_switch_stops_every_request(fake_client, monkeypatch):
    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    monkeypatch.setenv("SEARCHAPI_ENABLED", "false")

    assert "searchapi" not in service.get_capability_status()["web_search"]["configured"]
    assert all(item["provider"] != "searchapi" for item in jev_search.available_channels(service, "latest news", []))
    assert await service.call_searchapi_search("query") is None
    probe = await service.test_provider_connection("searchapi")
    assert probe["status"] == "disabled"
    assert fake_client.calls == []


def test_unconfigured_provider_is_not_reported_as_configured():
    status = service.get_capability_status()
    assert "searchapi" not in status["web_search"]["configured"]
    assert "searchapi" in status["web_search"]["fallback_chain"]
    assert all("searchapi" not in status[name]["configured"] for name in ("main_search", "docs_search", "web_fetch"))


def test_profile_is_experimental_and_search_only():
    profile = service.provider_profiles()["searchapi"]
    assert profile["experimental"] is True
    assert profile["capability"] == "web_search" and "capabilities" not in profile


def test_web_search_order_ends_with_searchapi_everywhere(monkeypatch):
    for key in ("ZHIPU_API_KEY", "ZHIPU_MCP_API_KEY", "TAVILY_API_KEY", "JINA_API_KEY", "FIRECRAWL_API_KEY",
                "TINYFISH_API_KEY", "DEEPSEEK_API_KEY", "YUANBAO_SECRET_ID", "YUANBAO_SECRET_KEY", "SPECSTREAM_API_KEY",
                "SEARCHAPI_API_KEY"):
        monkeypatch.setenv(key, "synthetic-key")
    status = service.get_capability_status()
    chain = status["web_search"]["fallback_chain"]

    assert chain[-1] == "searchapi"
    assert status["web_search"]["configured"] == chain
    assert service.RESEARCH_PROFILE_ORDER["web_search"] == chain
    assert "searchapi" not in status["web_fetch"]["fallback_chain"]
    profile_order = [provider for provider, profile in service.PROVIDER_PROFILES.items()
                     if "web_search" in (profile.get("capabilities") or [profile["capability"]])]
    assert profile_order == chain
    query = "latest news today"
    candidates = jev_search.available_channels(service, query, [])
    selected = jev_search.fallback_channels(service, query, candidates, len(candidates))
    assert [item["provider"] for item in selected if item["capability"] == "web_search"] == chain


# ---- probe, doctor and Jev dispatch -----------------------------------------------------


@pytest.mark.asyncio
async def test_probe_runs_one_search_without_resolving(fake_client, monkeypatch):
    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    fake_client.searches = [_organic(_goto(1, "t1"))]

    passed = await service.test_provider_connection("searchapi")

    assert passed["ok"] is True and passed["probe"] == "live"
    assert [call["method"] for call in fake_client.calls] == ["GET"]

    fake_client.searches = [_response({"error": "Invalid API key."}, 401)]
    failed = await service.test_provider_connection("searchapi")
    assert failed["status"] == "auth_error" and KEY not in json.dumps(failed)

    fake_client.searches = [_response({"error": "slow down"}, 429)]
    assert (await service.test_provider_connection("searchapi"))["status"] == "rate_limited"


@pytest.mark.asyncio
async def test_doctor_runs_the_probe_and_counts_it_as_retrieval(fake_client, monkeypatch):
    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    fake_client.searches = [_organic(_row(1))]

    info = await service.doctor()

    assert info["searchapi_connection_test"]["status"] == "ok"
    assert [call["method"] for call in fake_client.calls] == ["GET"]
    assert info["retrieval_connection_verified"] is True

    async def times_out():
        raise httpx.ReadTimeout("probe timed out")

    monkeypatch.setattr(service, "_test_searchapi_connection", times_out)
    assert (await service.doctor())["searchapi_connection_test"]["status"] == "timeout"


@pytest.mark.asyncio
async def test_service_search_failure_raises_like_other_web_providers(fake_client, monkeypatch):
    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    fake_client.searches = [_response({"error": "Invalid API key."}, 401)]

    with pytest.raises(service.ProviderCallError) as raised:
        await service.call_searchapi_search("query")

    assert raised.value.error_type == "auth_error"


@pytest.mark.asyncio
async def test_channel_executor_dispatches_search(monkeypatch):
    monkeypatch.setenv("SEARCHAPI_API_KEY", KEY)
    searches = []

    async def search(query, max_results=6):
        searches.append((query, max_results))
        return [{"title": "Doc", "url": "https://example.com/doc", "description": "Snippet", "provider": "searchapi"}]

    monkeypatch.setattr(service, "call_searchapi_search", search)
    channels = [item for item in jev_search.available_channels(service, "example docs", [])
                if item["provider"] == "searchapi"]
    assert [item["operation"] for item in channels] == ["search"]
    assert "verified" not in channels[0]["guidance"].lower()
    client = JevClient(replace(service.config.jev_settings(), api_key=""), time.monotonic() + 30)
    executor = jev_search.ChannelExecutor(service, client, count=3)

    found = await executor.execute(channels[0], "example docs")

    assert searches == [("example docs", 3)]
    assert found[0]["provider"] == "searchapi" and found[0]["read"] is False and found[0]["content"] == "Snippet"
