"""Exercise the native GenerateContent wire protocol without live credentials."""
import json

import httpx
import pytest

from smart_search import service
from smart_search.provider_errors import ProviderCallError
from smart_search.providers.gemini import GeminiSearchProvider

BASE = "https://generativelanguage.googleapis.com/v1beta"
KEY = "test-gemini-private-value"
MODEL = "gemini-example"
LINK = "https://example.org/doc"
PAYLOAD = {"candidates": [{
    "content": {"parts": [{"text": "generated text https://ignored.example/"}]},
    "groundingMetadata": {"groundingChunks": [
        None, {"web": {"uri": "file:///tmp/a"}}, {"web": {"uri": "https://user@host/"}},
        {"web": {"uri": LINK, "title": " Example "}}, {"web": {"uri": LINK}},
        {"retrievedContext": {"uri": "https://ignored.example/"}},
        {"web": {"uri": "https://example.org/b"}},
    ]},
}]}


def configure(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("GEMINI_SEARCH_API_KEY", KEY)
    monkeypatch.setenv("GEMINI_SEARCH_MODEL", "models/" + MODEL)


def provider(base=BASE, model=MODEL):
    return GeminiSearchProvider(base, KEY, model, 12, verify=False)


def respond(monkeypatch, response, *, verify=False):
    original = httpx.AsyncClient
    requests = []

    def handler(request):
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    def client(**kwargs):
        assert kwargs["follow_redirects"] is False
        assert kwargs["verify"] is verify
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    return requests


def test_requires_dedicated_credentials_and_explicit_model(monkeypatch):
    def enabled():
        return "gemini" in service.get_capability_status()["web_search"]["configured"]

    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.setenv("GEMINI_SEARCH_MODEL", MODEL)
    assert not enabled()
    monkeypatch.delenv("GEMINI_SEARCH_MODEL")
    monkeypatch.setenv("GEMINI_SEARCH_API_KEY", KEY)
    assert not enabled()
    configure(monkeypatch)
    assert enabled()
    monkeypatch.setenv("GEMINI_SEARCH_ENABLED", "false")
    assert not enabled()


@pytest.mark.asyncio
async def test_native_search_returns_only_web_grounding_links(monkeypatch):
    configure(monkeypatch)
    requests = respond(monkeypatch, httpx.Response(200, json=PAYLOAD), verify=True)
    result = await service.search("sample query", providers="gemini", fallback="off")
    assert result["ok"] and result["provider"] == "gemini"
    assert LINK in json.dumps(result)
    assert "ignored.example" not in json.dumps(result)
    request, = requests
    assert request.method == "POST"
    assert str(request.url) == f"{BASE}/models/{MODEL}:generateContent"
    assert request.headers["x-goog-api-key"] == KEY
    assert "authorization" not in request.headers
    assert json.loads(request.content) == {
        "contents": [{"role": "user", "parts": [{"text": "sample query"}]}],
        "tools": [{"google_search": {}}],
    }


@pytest.mark.asyncio
async def test_result_limit_deduplication_and_custom_base(monkeypatch):
    requests = respond(monkeypatch, httpx.Response(200, json=PAYLOAD))
    client = provider("https://example.org/gateway/v1beta/")
    first = {"provider": "gemini", "url": LINK, "title": "Example"}
    assert await client.search("q", 0) == []
    assert await client.search("q", 1) == [first]
    assert await client.search("q") == [first, {"provider": "gemini", "url": "https://example.org/b", "title": ""}]
    assert len(requests) == 2
    assert requests[0].url.path == f"/gateway/v1beta/models/{MODEL}:generateContent"


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [{"promptFeedback": {"blockReason": "SAFETY"}}, {"candidates": [{"content": {}}]}])
async def test_ungrounded_answer_has_no_sources(monkeypatch, payload):
    respond(monkeypatch, httpx.Response(200, json=payload))
    assert await provider().search("q") == []


@pytest.mark.asyncio
@pytest.mark.parametrize("response,kind", [
    (httpx.Response(401, text=KEY), "auth_error"),
    (httpx.Response(429, text=KEY), "rate_limited"),
    (httpx.Response(503, text=KEY), "network_error"),
    (httpx.Response(307, headers={"Location": "https://other.example/"}), "provider_error"),
    (httpx.Response(200, text="not JSON"), "parse_error"),
    (httpx.Response(200, json={}), "parse_error"),
    (httpx.Response(200, json={"candidates": [{"groundingMetadata": {"groundingChunks": {}}}]}), "parse_error"),
    (httpx.ReadTimeout(KEY), "timeout"),
])
async def test_classifies_errors_without_leaking_credentials(monkeypatch, response, kind):
    requests = respond(monkeypatch, response)
    with pytest.raises(ProviderCallError) as exc:
        await provider().search("q")
    assert exc.value.error_type == kind
    assert KEY not in str(exc.value)
    assert len(requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("base,model", [
    (BASE, "../bad"), ("http://example.org", MODEL), (BASE + "?key=bad", MODEL),
    ("https://user@host/", MODEL),
])
async def test_rejects_unsafe_paths_before_transmitting_key(monkeypatch, base, model):
    requests = respond(monkeypatch, httpx.Response(200, json=PAYLOAD))
    with pytest.raises(ProviderCallError) as exc:
        await provider(base, model).search("q")
    assert exc.value.error_type == "parameter_error"
    assert not requests


@pytest.mark.asyncio
async def test_doctor_verifies_retrieval_with_grounded_results(monkeypatch):
    configure(monkeypatch)
    requests = respond(monkeypatch, httpx.Response(200, json=PAYLOAD), verify=True)
    info = await service.doctor()
    assert info["gemini_connection_test"]["status"] == "ok"
    assert info["retrieval_connection_verified"] is True
    assert len(requests) == 1
