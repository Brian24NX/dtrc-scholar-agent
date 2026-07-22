"""Crossref source — the authoritative DOI registry, used mainly to verify DOIs.

Docs: https://api.crossref.org/  (no API key required)
"""

from __future__ import annotations

import re

from ..config import contact_email
from ..models import Paper
from .base import http_get_json, normalize_doi

BASE = "https://api.crossref.org"


def _mailto() -> dict:
    email = contact_email()
    return {"mailto": email} if email else {}


def _first(seq, default=None):
    return seq[0] if isinstance(seq, list) and seq else default


def _strip_jats(text: str | None) -> str | None:
    if not text:
        return None
    return re.sub(r"<[^>]+>", "", text).strip() or None


def _to_paper(msg: dict) -> Paper:
    authors = []
    for a in msg.get("author") or []:
        name = " ".join(p for p in [a.get("given"), a.get("family")] if p) or a.get("name")
        if name:
            authors.append(name)
    year = None
    issued = ((msg.get("issued") or {}).get("date-parts") or [[None]])
    if issued and issued[0]:
        year = issued[0][0]
    return Paper(
        source="crossref",
        source_id=msg.get("DOI"),
        title=_first(msg.get("title")) or "(untitled)",
        authors=authors,
        year=year,
        venue=_first(msg.get("container-title")),
        doi=normalize_doi(msg.get("DOI") or ""),
        url=msg.get("URL"),
        abstract=_strip_jats(msg.get("abstract")),
        cited_by_count=msg.get("is-referenced-by-count"),
        type=msg.get("type"),
    )


def get_by_doi(doi: str) -> Paper | None:
    """Return the Crossref record for a DOI, or ``None`` if it does not exist."""
    doi = normalize_doi(doi)
    if not doi:
        return None
    try:
        data = http_get_json(f"{BASE}/works/{doi}", _mailto())
    except Exception:
        # Crossref returns 404 for unknown DOIs; base wraps it as SourceError.
        return None
    msg = data.get("message")
    return _to_paper(msg) if msg else None


def search(query: str, *, limit: int = 8) -> tuple[list[Paper], int | None]:
    params = {"query": query, "rows": max(1, min(int(limit), 25)), **_mailto()}
    data = http_get_json(f"{BASE}/works", params)
    message = data.get("message") or {}
    papers = [_to_paper(m) for m in message.get("items", [])]
    return papers, message.get("total-results")
