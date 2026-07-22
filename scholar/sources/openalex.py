"""OpenAlex source — broad, keyless coverage across all fields.

Docs: https://docs.openalex.org/  (no API key required)
"""

from __future__ import annotations

from ..config import contact_email
from ..models import Paper
from .base import http_get_json, normalize_doi, reconstruct_abstract

BASE = "https://api.openalex.org"


def _mailto() -> dict:
    email = contact_email()
    return {"mailto": email} if email else {}


def short_id(openalex_id: str | None) -> str | None:
    """'https://openalex.org/W123' -> 'W123'."""
    if not openalex_id:
        return None
    return openalex_id.rstrip("/").rsplit("/", 1)[-1]


def _to_paper(work: dict) -> Paper:
    ids = work.get("ids") or {}
    doi = work.get("doi")
    if doi:
        doi = normalize_doi(doi)
    pmid = None
    if ids.get("pmid"):
        pmid = str(ids["pmid"]).rstrip("/").rsplit("/", 1)[-1]

    authors = [
        (a.get("author") or {}).get("display_name")
        for a in (work.get("authorships") or [])
    ]
    primary = work.get("primary_location") or {}
    source = primary.get("source") or {}
    oa = work.get("open_access") or {}
    best_oa = work.get("best_oa_location") or {}

    return Paper(
        source="openalex",
        source_id=work.get("id"),
        title=work.get("title") or work.get("display_name") or "(untitled)",
        authors=[a for a in authors if a],
        year=work.get("publication_year"),
        venue=source.get("display_name"),
        doi=doi,
        pmid=pmid,
        url=(primary.get("landing_page_url") or ids.get("openalex") or work.get("id")),
        oa_url=(best_oa.get("pdf_url") or oa.get("oa_url")),
        abstract=reconstruct_abstract(work.get("abstract_inverted_index")),
        cited_by_count=work.get("cited_by_count"),
        is_open_access=oa.get("is_oa"),
        is_retracted=bool(work.get("is_retracted")),
        type=work.get("type"),
    )


def search(
    query: str,
    *,
    limit: int = 8,
    from_year: int | None = None,
    to_year: int | None = None,
    open_access_only: bool = False,
) -> tuple[list[Paper], int | None]:
    filters: list[str] = []
    if from_year:
        filters.append(f"from_publication_date:{int(from_year)}-01-01")
    if to_year:
        filters.append(f"to_publication_date:{int(to_year)}-12-31")
    if open_access_only:
        filters.append("is_oa:true")
    params = {"search": query, "per-page": max(1, min(int(limit), 25)), **_mailto()}
    if filters:
        params["filter"] = ",".join(filters)
    data = http_get_json(f"{BASE}/works", params)
    papers = [_to_paper(w) for w in data.get("results", [])]
    total = (data.get("meta") or {}).get("count")
    return papers, total


def get_by_doi(doi: str) -> Paper | None:
    doi = normalize_doi(doi)
    if not doi:
        return None
    data = http_get_json(f"{BASE}/works", {"filter": f"doi:{doi}", **_mailto()})
    results = data.get("results") or []
    return _to_paper(results[0]) if results else None


def citing_works(openalex_short_id: str, *, limit: int = 8) -> list[Paper]:
    """Works that cite the given OpenAlex work id (Wxxxx)."""
    params = {
        "filter": f"cites:{openalex_short_id}",
        "per-page": max(1, min(int(limit), 25)),
        "sort": "cited_by_count:desc",
        **_mailto(),
    }
    data = http_get_json(f"{BASE}/works", params)
    return [_to_paper(w) for w in data.get("results", [])]
