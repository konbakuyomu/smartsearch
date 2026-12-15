"""Offline contracts for the opt-in paper text layer. No Poppler installation required."""
import asyncio
import json
from pathlib import Path
import sys
import time
from unittest.mock import AsyncMock

import httpx
import pytest

from smart_search import cli, local_pdf, service


PAPER = "https://arxiv.org/pdf/1706.03762"
TEXT = "Results from the synthetic experiment. " * 10


@pytest.mark.parametrize("url", [
    PAPER, PAPER + "v3.pdf", "https://proceedings.mlr.press/v70/guo17a/guo17a.pdf",
    "https://aclanthology.org/N19-1423.pdf", "https://aclanthology.org/2024.acl-long.123.pdf",
])
def test_paper_links(url):
    assert local_pdf.supports(url)


@pytest.mark.parametrize("url", [
    PAPER.replace("https:", "http:"), PAPER.replace("org/", "org.example/"), PAPER.replace("org/", "org:443/"),
    PAPER.replace("arxiv", "user@arxiv"), PAPER + "?download=1", PAPER + "#page=2", PAPER + "\n",
    PAPER + "/../private.pdf", PAPER + "%2f", PAPER + "\\x", PAPER.replace("/pdf/", "/abs/"),
    "https://127.0.0.1/paper.pdf", "https://aclanthology.org/private.pdf", "file:///paper.pdf",
])
def test_unsupported_links(url):
    assert not local_pdf.supports(url)


@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setenv("FIRECRAWL_API_KEY", "test-firecrawl")
    mock = AsyncMock(return_value="Cloud text")
    monkeypatch.setattr(service, "call_firecrawl_scrape", mock)
    return mock


def test_cli_opt_in_only(monkeypatch, cloud, capsys):
    read = AsyncMock(return_value=(TEXT, 1))
    monkeypatch.setattr(local_pdf, "read", read)
    args = ["fetch", PAPER]
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out)["provider"] == "firecrawl"
    read.assert_not_awaited()
    assert cli.main([*args, "--local-pdf"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["provider"] == "local-pdf"
    assert result["provider_attempts"][0]["pdf"] == {"text_only": True, "pages": 1}
    cloud.assert_awaited_once_with(PAPER)
    read.assert_awaited_once_with(PAPER)


@pytest.mark.asyncio
async def test_download_extract_and_cleanup(monkeypatch):
    requests, files = [], []
    original = httpx.AsyncClient

    def respond(request):
        requests.append(request)
        return httpx.Response(200, stream=httpx.ByteStream(b"%PDF-1.7\nsynthetic\n%%EOF\n"))

    def client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(transport=httpx.MockTransport(respond), **kwargs)

    async def run(tool, *args):
        if tool == "pdfinfo":
            files.append(Path(args[0]))
            assert files[0].is_file()
            return "Pages: 2\nEncrypted: no\n"
        assert tool == "pdftotext" and args[-2] == str(files[0])
        return f"{TEXT}A\f{TEXT}B\f"

    monkeypatch.setattr(httpx, "AsyncClient", client)
    monkeypatch.setattr(local_pdf, "_tool", lambda name: name)
    monkeypatch.setattr(local_pdf, "_run", run)
    result = await service.fetch(PAPER, local_pdf=True)
    assert result["pdf"] == {"pages": 2, "text_only": True}
    assert "text layer only" in result["content"] and "PDF 2/2" in result["content"]
    assert not files[0].exists()
    assert len(requests) == 1 and str(requests[0].url) == PAPER
    assert not {"authorization", "cookie", "proxy-authorization"} & set(requests[0].headers)


@pytest.mark.asyncio
@pytest.mark.parametrize("code,headers,body", [
    (302, {"location": "https://example.org/other.pdf"}, b""),
    (206, {}, b"%PDF-1.7\n%%EOF"),
    (200, {"content-encoding": "gzip"}, b"not compressed"),
    (200, {"content-length": "120"}, b"%PDF-1.7\n%%EOF"),
    (200, {"content-length": "22"}, b"%PDF-1.7\n%%EOF"),
    (200, {}, b"%PDF-1.7" + b"x" * 32 + b"%%EOF"),
    (200, {}, b"<html>not PDF</html>"),
    (200, {}, b"%PDF-1.7\ntruncated"),
])
async def test_reject_before_parsing(monkeypatch, cloud, code, headers, body):
    requests = []

    def origin(request):
        requests.append(str(request.url))
        return httpx.Response(code, headers=headers, stream=httpx.ByteStream(body))

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(origin), **kw))
    monkeypatch.setattr(local_pdf, "_tool", lambda name: name)
    monkeypatch.setattr(local_pdf, "MAX_BYTES", 32)
    run = AsyncMock()
    monkeypatch.setattr(local_pdf, "_run", run)
    result = await service.fetch(PAPER, local_pdf=True)
    assert requests == [PAPER]
    run.assert_not_awaited()
    assert result["provider"] == "firecrawl" and result["fallback_used"]
    cloud.assert_awaited_once_with(PAPER)


@pytest.mark.parametrize("text", [
    TEXT + "\f", TEXT + "\f\f", TEXT + "\f7\f", TEXT + "\f" + "x\ufffd" * 200,
    TEXT + "\f" + TEXT + "(cid:1)", TEXT + "\f" + TEXT + "\x00", "\f\f",
])
def test_incomplete_or_damaged_second_page(text):
    with pytest.raises(ValueError):
        local_pdf._pages(text, 2)


def test_isolated_math_control_is_visible():
    assert local_pdf._pages("x" * 1000 + "\x10\f", 1) == ["x" * 1000 + "\ufffd"]


@pytest.mark.asyncio
async def test_missing_tools_do_not_download(monkeypatch, cloud):
    monkeypatch.setenv("PATH", ".")
    download = AsyncMock()
    monkeypatch.setattr(local_pdf, "_download", download)
    result = await service.fetch(PAPER, local_pdf=True)
    download.assert_not_awaited()
    assert result["provider_attempts"][0]["pdf_reason"] == "missing_tool"
    cloud.assert_awaited_once()


@pytest.mark.asyncio
async def test_subprocess_limits_and_environment(monkeypatch):
    monkeypatch.setenv("FIRECRAWL_API_KEY", "test-secret")
    output = await local_pdf._run(sys.executable, "-c", "import os; print(os.getenv('FIRECRAWL_API_KEY'))")
    assert output.strip() == "None"
    monkeypatch.setattr(local_pdf, "MAX_OUTPUT", 10)
    with pytest.raises(ValueError, match="output"):
        await local_pdf._run(sys.executable, "-c", "print('x' * 100000)")


@pytest.mark.asyncio
async def test_local_timeout_preserves_cloud_budget(monkeypatch, cloud):
    cancelled = asyncio.Event()

    async def slow(url):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr(local_pdf, "read", slow)
    result = await service.fetch(PAPER, local_pdf=True, timeout_seconds=.3)
    assert cancelled.is_set()
    assert result["provider"] == "firecrawl"
    assert result["provider_attempts"][0]["pdf_reason"] == "local_timeout"
    assert not result["provider_notices"]
    cloud.assert_awaited_once_with(PAPER)


@pytest.mark.asyncio
async def test_only_allowed_unclaimed_readers_with_time_left(monkeypatch, cloud):
    read = AsyncMock(return_value=(TEXT, 1))
    monkeypatch.setattr(local_pdf, "read", read)
    for opts in ({"allowed_providers": set()}, {"claimed": {"local-pdf"}}, {"deadline": time.monotonic() - 1}):
        data, _ = await service._run_web_fetch_fallback(
            PAPER, local_pdf=True, **{"allowed_providers": {"local-pdf"}, **opts})
        assert not data
    read.assert_not_awaited()
    claimed, attempts = set(), []
    result, log = await service._run_web_fetch_fallback(
        PAPER, local_pdf=True, allowed_providers={"local-pdf"}, claimed=claimed, attempts=attempts)
    assert result["provider"] == "local-pdf" and log is attempts and claimed == {"local-pdf"}
    cloud.assert_not_awaited()


@pytest.mark.parametrize("metadata", [
    "Pages: 1\nEncrypted: yes\n", "Pages: 201\nEncrypted: no\n", "Pages: 0\nEncrypted: no\n",
    "Pages: 1\nPages: 2\nEncrypted: no\n", "Pages: 2\nEncrypted: no\n",
])
@pytest.mark.asyncio
async def test_incomplete_or_unsupported_pdf_never_returns_partial_text(monkeypatch, cloud, metadata):
    async def download(url, path):
        path.write_bytes(b"%PDF-1.7\n%%EOF\n")
    run = AsyncMock(side_effect=[metadata, TEXT + "\f"])
    monkeypatch.setattr(local_pdf, "_download", download)
    monkeypatch.setattr(local_pdf, "_tool", lambda name: name)
    monkeypatch.setattr(local_pdf, "_run", run)
    result = await service.fetch(PAPER, local_pdf=True)
    assert result["content"] == "Cloud text" and "pdf" not in result
    assert run.await_count == (2 if metadata == "Pages: 2\nEncrypted: no\n" else 1)
    cloud.assert_awaited_once_with(PAPER)
