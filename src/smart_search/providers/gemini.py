"""Native Gemini GenerateContent with Google Search grounding (experimental)."""

import re
from urllib.parse import urlsplit

import httpx

from ..i18n import source_message
from ..provider_errors import ProviderCallError, provider_call_error


def _web_sources(payload: object, limit: int) -> list[dict]:
    """Return discovery links only. Generated prose is not fetched page text."""
    if not isinstance(payload, dict) or not isinstance(payload.get("candidates"), list):
        feedback = payload.get("promptFeedback") if isinstance(payload, dict) else None
        if isinstance(feedback, dict) and feedback.get("blockReason"):
            return []
        raise ProviderCallError("parse_error", source_message("Gemini response is missing candidates."))
    results = []
    seen = set()
    for candidate in payload["candidates"]:
        metadata = candidate.get("groundingMetadata", {}) if isinstance(candidate, dict) else None
        chunks = metadata.get("groundingChunks", []) if isinstance(metadata, dict) else None
        if not isinstance(chunks, list):
            raise ProviderCallError("parse_error", source_message("Invalid Gemini grounding metadata."))
        for chunk in chunks:
            web = chunk.get("web") if isinstance(chunk, dict) else None
            if not isinstance(web, dict) or not isinstance(web.get("uri"), str):
                continue
            url = web["uri"].strip()
            try:
                parts = urlsplit(url)
                if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
                    continue
            except ValueError:
                continue
            if url in seen:
                continue
            seen.add(url)
            title = web.get("title")
            results.append({"provider": "gemini", "url": url,
                            "title": title.strip() if isinstance(title, str) else ""})
            if len(results) >= limit:
                return results
    return results


class GeminiSearchProvider:
    def __init__(self, api_url: str, api_key: str, model: str, timeout: float, *, verify: bool):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self.model = model.removeprefix("models/")
        self.timeout = timeout
        self.verify = verify

    async def search(self, query: str, max_results: int = 5) -> list[dict]:
        if max_results <= 0:
            return []
        if not self.api_key or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", self.model):
            raise ProviderCallError("parameter_error", source_message("Set a Gemini search key and a valid model ID."))
        try:
            base = urlsplit(self.api_url)
            if base.scheme != "https" or not base.hostname or base.username is not None or base.query or base.fragment:
                raise ValueError
        except ValueError:
            raise ProviderCallError("parameter_error", source_message("Use an HTTPS base URL for Gemini search.")) from None
        url = f"{self.api_url}/models/{self.model}:generateContent"
        body = {"contents": [{"role": "user", "parts": [{"text": query}]}],
                "tools": [{"google_search": {}}]}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, verify=self.verify, follow_redirects=False) as client:
                response = await client.post(url, headers={"x-goog-api-key": self.api_key}, json=body)
                response.raise_for_status()
                return _web_sources(response.json(), max_results)
        except (httpx.HTTPError, ValueError) as exc:
            raise provider_call_error(exc, additional_secrets=(self.api_key,)) from None
