"""Public collect contract. No provider request may escape the explicit list."""

import asyncio
import json

import httpx
import pytest

from smart_search import cli, service
from smart_search.collection import _link_key


@pytest.fixture
def engines(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    monkeypatch.setenv("TYPESAFE_API_KEY", "judge-test")
    monkeypatch.setenv("XAI_API_KEY", "unrequested")
    calls = []

    async def exa(query, **kwargs):
        calls.append(("exa", query))
        return {"ok": True, "results": [{"url": "https://Example.org:443/a?utm_source=exa"},
                                        {"url": "https://example.org/b"}, {"url": "javascript:bad"}]}

    async def tavily(query, count):
        calls.append(("tavily", query))
        return [{"url": "https://example.org/c"}, {"url": "https://example.org/a", "title": "A"}]

    monkeypatch.setattr(service, "exa_search", exa)
    monkeypatch.setattr(service, "call_tavily_search", tavily)
    return calls


@pytest.mark.asyncio
async def test_parallel_discovery_preserves_order_and_provenance(engines, monkeypatch):
    started = asyncio.Event()
    original = service.exa_search

    async def exa(*args, **kwargs):
        await started.wait()
        return await original(*args, **kwargs)

    tavily = service.call_tavily_search

    async def signal(*args):
        started.set()
        return await tavily(*args)

    monkeypatch.setattr(service, "exa_search", exa)
    monkeypatch.setattr(service, "call_tavily_search", signal)
    result = await service.collect("same", providers="Exa, tavily,exa", timeout_seconds=2)
    assert engines == [("tavily", "same"), ("exa", "same")]
    assert result["ok"] and not result["degraded"] and not result["partial_success"]
    assert result["providers_used"] == ["exa", "tavily"]
    assert [a["result_count"] for a in result["provider_attempts"]] == [2, 2]
    assert result["sources_count"] == 3 and result["read_count"] == 0
    assert result["sources"] == [
        {"url": "https://Example.org:443/a?utm_source=exa", "found_by": ["exa", "tavily"], "title": "A", "read": False},
        {"url": "https://example.org/c", "found_by": ["tavily"], "title": "", "read": False},
        {"url": "https://example.org/b", "found_by": ["exa"], "title": "", "read": False},
    ]


def test_link_keys_reject_invalid_links_and_preserve_distinct_targets():
    assert _link_key("https://EXAMPLE.org:443/a?gclid=g&x=3&UtM_source=e") == "https://example.org/a?x=3"
    assert _link_key("http://[::1]:8000/") == "http://[::1]:8000/"
    assert not any(_link_key(url) for url in [None, "http://", "https://a:b@site", "https://[bad", "ftp://file",
                                             "https://a:no/path", "https://x/a b", "https://x\\@bad"])
    variants = ["a", "A", "a/", "a#one", "a#two", "a#/route", "a?id=1", "a?id=2", "a?b&c", "a?c&b"]
    assert len({_link_key("https://example.org/" + path) for path in variants}) == len(variants)


@pytest.mark.asyncio
@pytest.mark.parametrize("providers", ["", "auto", "exa,", "exa,bad", "exa,jina", "context7", "sciverse", "xai-responses"])
async def test_invalid_selection_never_dispatches(engines, providers):
    result = await service.collect("question", providers=providers)
    assert not result["ok"] and result["error_type"] == "parameter_error"
    assert not engines and not result["provider_attempts"]


@pytest.mark.asyncio
async def test_no_expansion_of_restricted_or_invalid_queries(engines):
    for query, seconds in [(" ", 2), ("q", 0), ("q", float("nan")), ("q", float("inf"))]:
        result = await service.collect(query, providers="exa", timeout_seconds=seconds)
        assert result["error_type"] == "parameter_error"
    restricted = await service.collect("Only use https://example.org/a", providers="exa,tavily")
    assert not restricted["ok"] and not engines


@pytest.mark.asyncio
@pytest.mark.parametrize("block", ["disabled", "missing", "cooldown", "excluded"])
async def test_skip_unavailable_without_substitution(engines, monkeypatch, block):
    if block == "disabled":
        monkeypatch.setenv("TAVILY_ENABLED", "false")
    elif block == "missing":
        monkeypatch.delenv("TAVILY_API_KEY")
    elif block == "excluded":
        monkeypatch.setenv("SMART_SEARCH_RESEARCH_DISABLED_PROVIDERS", "tavily")
    else:
        monkeypatch.setattr(service, "_provider_health_status", lambda p: {"state": "cooldown"} if p == "tavily" else {})
    result = await service.collect("question", providers="tavily,exa")
    assert engines == [("exa", "question")]
    assert result["ok"] and result["degraded"] and result["partial_success"]
    assert [a["status"] for a in result["provider_attempts"]] == ["skipped", "ok"]


@pytest.mark.asyncio
async def test_deadline_preserves_completed_links_and_cancels_straggler(engines, monkeypatch):
    cancelled = asyncio.Event()

    async def slow(*args):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr(service, "call_tavily_search", slow)
    result = await service.collect("q", providers="tavily,exa", timeout_seconds=.3)
    assert result["ok"] and result["partial_success"] and result["sources_count"] == 2
    assert result["provider_attempts"][0]["error_type"] == "timeout"
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_empty_and_error_do_not_create_sources_or_leak_credentials(engines, monkeypatch):
    async def broken(*args):
        raise RuntimeError("Bearer tavily-test")

    async def invalid(*args, **kwargs):
        return {"ok": True, "results": [{"url": "file:///private"}, {"title": "Missing URL"}]}

    monkeypatch.setattr(service, "call_tavily_search", broken)
    monkeypatch.setattr(service, "exa_search", invalid)
    result = await service.collect("q", providers="exa,tavily")
    assert not result["ok"] and not result["sources"] and not result["partial_success"]
    assert [a["status"] for a in result["provider_attempts"]] == ["empty", "error"]
    assert "tavily-test" not in json.dumps(result)


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["unconfigured", "missing", "failed", "completed"])
async def test_model_requires_explicit_web_evidence(engines, monkeypatch, tool):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "test-primary")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "other-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    monkeypatch.setenv("OPENAI_COMPATIBLE_STREAM", "false")
    if tool != "unconfigured":
        monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")
    requests = []
    original = httpx.AsyncClient

    def handler(request):
        requests.append((request.url.host, json.loads(request.content)["model"]))
        output = [{"type": "message", "content": [{"type": "output_text", "text": "The retrieved record is available.",
                   "annotations": [{"type": "url_citation", "url": "https://example.org/model", "title": "M"}]}]}]
        if tool != "missing":
            output.insert(0, {"type": "web_search_call", "id": "w", "status": tool})
        return httpx.Response(200, json={"output": output, "status": "completed"})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    result = await service.collect("question", providers="exa,openai-compatible")
    assert requests == ([] if tool == "unconfigured" else [("relay.example", "test-primary")])
    assert result["degraded"] == (tool != "completed")
    assert result["sources_count"] == (3 if tool == "completed" else 2)
    assert bool(result["provider_attempts"][1].get("web_search_verified")) == (tool == "completed")
    assert "retrieved record" not in json.dumps(result)


def test_cli_output_status_and_localization(engines, capsys, tmp_path):
    output = tmp_path / "links.json"
    args = ["collect", "q", "--providers", "exa,tavily"]
    assert cli.main([*args, "--output", str(output)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result == json.loads(output.read_text()) and result["read_count"] == 0
    assert cli.main([*args, "--format", "markdown", "--lang", "zh"]) == 0
    md = capsys.readouterr().out
    assert "未读" in md and "exa, tavily" in md and "https://example.org/b" in md
    assert cli.main([*args, "--format", "content"]) == 0
    assert "https://example.org/c\ttavily" in capsys.readouterr().out
    assert cli.main(["collect", "q", "--providers", "auto"]) == cli.EXIT_PARAMETER_ERROR
    assert not json.loads(capsys.readouterr().out)["ok"]
    assert cli.main(["collect", "q", "--providers", "firecrawl"]) == cli.EXIT_CONFIG_ERROR
