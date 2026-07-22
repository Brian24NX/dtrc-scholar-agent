"""Shared HTTP + parsing helpers for scholarly sources (standard library only)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher

from ..config import http_timeout, user_agent


class SourceError(RuntimeError):
    """Raised when a scholarly API is unreachable or returns an error.

    Callers degrade gracefully (report the failure) instead of crashing, so a
    single flaky database never takes the agent down.
    """


def http_get_json(url: str, params: dict | None = None) -> dict:
    """GET JSON with a polite User-Agent and a bounded timeout.

    Empty/None parameter values are dropped. Raises :class:`SourceError` on any
    transport or HTTP error.
    """
    if params:
        clean = {k: v for k, v in params.items() if v not in (None, "")}
        if clean:
            url = f"{url}?{urllib.parse.urlencode(clean)}"
    request = urllib.request.Request(
        url, headers={"User-Agent": user_agent(), "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=http_timeout()) as resp:
            payload = resp.read()
    except urllib.error.HTTPError as exc:
        raise SourceError(f"{url} returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SourceError(f"Could not reach {url}: {exc}") from exc
    try:
        return json.loads(payload)
    except (ValueError, TypeError) as exc:
        raise SourceError(f"{url} returned non-JSON content") from exc


def normalize_doi(value: str) -> str:
    """Strip common prefixes to a bare ``10.xxxx/...`` DOI, lower-cased."""
    s = (value or "").strip()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().rstrip(".").lower()


_DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", re.IGNORECASE)


def extract_doi(text: str) -> str | None:
    """Pull the first DOI out of a free-text reference string, if present."""
    if not text:
        return None
    match = _DOI_RE.search(text)
    if not match:
        return None
    return match.group(0).rstrip(".,;)]}").lower()


def title_similarity(a: str, b: str) -> float:
    """Rough 0..1 similarity of two titles (for verifying references without a DOI)."""
    if not a or not b:
        return 0.0

    def norm(s: str) -> str:
        return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()

    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def reconstruct_abstract(inverted_index: dict | None, *, max_words: int = 300) -> str | None:
    """Rebuild plain-text abstract from an OpenAlex ``abstract_inverted_index``."""
    if not inverted_index:
        return None
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        for idx in idxs:
            positions.append((idx, word))
    if not positions:
        return None
    positions.sort(key=lambda p: p[0])
    words = [w for _, w in positions[:max_words]]
    text = " ".join(words)
    if len(positions) > max_words:
        text += " …"
    return text
