"""Optional Poppler text extraction for explicitly supplied paper URLs."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import os
from pathlib import Path
import re
import tempfile

import httpx

from .i18n import current_language, source_message


PROVIDER = "local-pdf"
MAX_SECONDS = 12.0
MAX_BYTES = 24 * 1024 * 1024
MAX_OUTPUT = 4 * 1024 * 1024
MAX_PAGES = 200
# Match the entire input, without decoding, rewriting or resolving a different URL.
_PAPER = re.compile(
    r"https://(?:arxiv\.org/pdf/[0-9]{4}\.[0-9]{4,5}(?:v[1-9][0-9]*)?(?:\.pdf)?"
    r"|proceedings\.mlr\.press/v[0-9]+/([A-Za-z0-9_-]+)/\1\.pdf"
    r"|aclanthology\.org/(?:[A-Z][0-9]{2}-[0-9]{4}|[0-9]{4}\.[a-z0-9-]+\.[0-9]+)\.pdf)"
)


def supports(url: str) -> bool:
    return len(url) <= 256 and _PAPER.fullmatch(url) is not None


def _tool(name: str) -> str:
    # Older Windows versions of shutil.which implicitly search the working
    # directory. Only use executables from absolute PATH entries.
    if os.name == "nt":
        name += ".exe"
    for entry in os.get_exec_path():
        path = Path(entry) / name
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise FileNotFoundError


async def _download(url: str, path: Path) -> None:
    headers = {"Accept": "application/pdf", "Accept-Encoding": "identity"}
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=MAX_SECONDS) as client:
        async with client.stream("GET", url, headers=headers) as response:
            if (response.status_code != 200 or "content-range" in response.headers
                    or response.headers.get("content-encoding", "identity").lower() != "identity"):
                raise ValueError("origin")
            size = response.headers.get("content-length")
            if size is not None and not 0 < int(size) <= MAX_BYTES:
                raise ValueError("size")
            with path.open("wb") as output:
                async for chunk in response.aiter_raw(65536):
                    if output.tell() + len(chunk) > MAX_BYTES:
                        raise ValueError("size")
                    output.write(chunk)
                if size is not None and output.tell() != int(size):
                    raise ValueError("incomplete")


async def _run(executable: str, *args: str) -> str:
    # Pass neither provider credentials nor the user's Poppler configuration.
    env = {"LC_ALL": "C"}
    if os.name == "nt" and "SystemRoot" in os.environ:
        env["SystemRoot"] = os.environ["SystemRoot"]
    proc = await asyncio.create_subprocess_exec(
        executable, *args, env=env, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output = bytearray()
        while chunk := await proc.stdout.read(65536):
            if len(output) + len(chunk) > MAX_OUTPUT:
                raise ValueError("output")
            output.extend(chunk)
        if await proc.wait():
            raise ValueError("conversion")
        return output.decode("utf-8")
    finally:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.communicate()


def _pages(text: str, count: int) -> list[str]:
    # pdftotext emits a form feed for each physical page, even a blank one.
    pages = text.removesuffix("\f").split("\f")
    if len(pages) != count or len(text) < 200 * count:
        raise ValueError("incomplete")
    for i, page in enumerate(pages):
        # Mathematical fonts can yield a few control codes in otherwise usable
        # prose. Mark those glyphs visibly, reject a damaged page as a whole.
        page = re.sub(r"[\x01-\x08\x0b\x0e-\x1f\x7f-\x9f]", "\ufffd", page)
        if (sum(c.isalnum() for c in page) < 35 or "(cid:" in page or "\x00" in page
                or page.count("\ufffd") > len(page) // 500):
            raise ValueError("text_layer")
        pages[i] = page
    return pages


async def read(url: str) -> tuple[str, int]:
    if not supports(url):
        raise ValueError("unsupported")
    info, convert = _tool("pdfinfo"), _tool("pdftotext")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "paper.pdf"
        await _download(url, path)
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("format")
            stream.seek(max(0, path.stat().st_size - 4096))
            if not stream.read().rstrip().endswith(b"%%EOF"):
                raise ValueError("incomplete")
        meta = await _run(info, str(path))
        counts = re.findall(r"^Pages:[ \t]+([0-9]+)\s*$", meta, re.M)
        if (len(counts) != 1 or not 1 <= int(counts[0]) <= MAX_PAGES
                or re.findall(r"^Encrypted:[ \t]+(\S+)", meta, re.M) != ["no"]):
            raise ValueError("metadata")
        count = int(counts[0])
        text = await _run(convert, "-enc", "UTF-8", "-eol", "unix", str(path), "-")
    pages = _pages(text, count)
    note = source_message("PDF text layer only. Check figures, formulas and tables in the original.")
    body = "\n\n".join(f"<!-- PDF {i}/{count} -->\n{page.strip()}" for i, page in enumerate(pages, 1))
    return f"> {note.render(current_language())}\n\n{body}", count
