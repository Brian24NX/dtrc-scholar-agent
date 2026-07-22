"""Europe PMC source — biomedical & life-sciences literature (keyless).

Docs: https://europepmc.org/RestfulWebService  (no API key required)
Especially useful for the WashU Medical Campus / clinical research.
"""

from __future__ import annotations

from ..models import Paper
from .base import http_get_json, normalize_doi

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"


def _to_paper(result: dict) -> Paper:
    author_string = result.get("authorString") or ""
    authors = [a.strip().rstrip(".") for a in author_string.split(",") if a.strip()]
    journal = ((result.get("journalInfo") or {}).get("journal") or {}).get("title")
    doi = normalize_doi(result.get("doi") or "") or None
    source = result.get("source")
    ext_id = result.get("id")
    url = None
    if doi:
        url = f"https://doi.org/{doi}"
    elif source and ext_id:
        url = f"https://europepmc.org/article/{source}/{ext_id}"
    year = None
    if result.get("pubYear"):
        try:
            year = int(result["pubYear"])
        except (ValueError, TypeError):
            year = None
    return Paper(
        source="europepmc",
        source_id=ext_id,
        title=result.get("title") or "(untitled)",
        authors=authors,
        year=year,
        venue=journal,
        doi=doi,
        pmid=result.get("pmid"),
        url=url,
        abstract=result.get("abstractText"),
        cited_by_count=result.get("citedByCount"),
        is_open_access=(result.get("isOpenAccess") == "Y"),
        type=result.get("pubType"),
    )


def search(query: str, *, limit: int = 8) -> tuple[list[Paper], int | None]:
    params = {
        "query": query,
        "format": "json",
        "pageSize": max(1, min(int(limit), 25)),
        "resultType": "core",  # includes abstractText
    }
    data = http_get_json(f"{BASE}/search", params)
    results = (data.get("resultList") or {}).get("result", [])
    return [_to_paper(r) for r in results], data.get("hitCount")
