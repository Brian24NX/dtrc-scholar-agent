"""High-level facade the agent's tools call.

Each function returns a plain JSON-able dict — the exact shape the LLM sees as a
tool result. Every ``papers`` entry comes from a real API record. On failure we
return an explicit error/empty result (never invented data) so the model can
report uncertainty instead of guessing.
"""

from __future__ import annotations

import os
from typing import Any

from . import verify as _verify
from .sources import crossref, europepmc, openalex
from .sources.base import SourceError, normalize_doi

_SEARCH_SOURCES = {"openalex", "europepmc", "crossref"}


def search(
    query: str,
    *,
    limit: int = 8,
    from_year: int = 0,
    to_year: int = 0,
    open_access_only: bool = False,
    source: str = "openalex",
) -> dict[str, Any]:
    query = (query or "").strip()
    if not query:
        return {"ok": False, "error": "Empty query. Provide a topic or research question."}
    src = (source or "openalex").lower().strip()
    if src not in _SEARCH_SOURCES:
        return {"ok": False, "error": f"Unknown source '{source}'. Use openalex, europepmc, or crossref."}

    from_y = from_year or None
    to_y = to_year or None
    try:
        if src == "openalex":
            papers, total = openalex.search(
                query, limit=limit, from_year=from_y, to_year=to_y, open_access_only=open_access_only
            )
        elif src == "europepmc":
            papers, total = europepmc.search(query, limit=limit)
        else:
            papers, total = crossref.search(query, limit=limit)
    except SourceError as exc:
        return {
            "ok": False,
            "source": src,
            "query": query,
            "error": str(exc),
            "note": "The scholarly source was unreachable. Do not fabricate results; retry or try another source.",
        }

    notes: list[str] = []
    if src != "openalex" and (from_y or to_y or open_access_only):
        notes.append(f"Year / open-access filters apply only to source 'openalex'; ignored for '{src}'.")
    if not papers:
        notes.append("No papers matched. Consider broadening the query or removing filters.")
    if any(p.is_retracted for p in papers):
        notes.append("One or more results are RETRACTED and are marked as such — do not cite them as valid evidence.")

    return {
        "ok": True,
        "source": src,
        "query": query,
        "total_found": total,
        "returned": len(papers),
        "papers": [p.to_dict() for p in papers],
        "notes": notes,
    }


def get_by_doi(doi: str) -> dict[str, Any]:
    doi_n = normalize_doi(doi or "")
    if not doi_n:
        return {"ok": False, "found": False, "error": "No DOI provided."}
    oa = cr = None
    try:
        oa = openalex.get_by_doi(doi_n)
    except SourceError:
        pass
    try:
        cr = crossref.get_by_doi(doi_n)
    except SourceError:
        pass

    paper = oa or cr  # prefer OpenAlex (abstract + retraction flag)
    if not paper:
        return {
            "ok": True,
            "found": False,
            "doi": doi_n,
            "note": "No record found for this DOI in OpenAlex or Crossref. It may be fabricated, "
            "mistyped, or unindexed — do not cite it as a real source.",
        }
    out: dict[str, Any] = {"ok": True, "found": True, "doi": doi_n, "paper": paper.to_dict()}
    if oa and oa.is_retracted:
        out["warning"] = "This work is flagged as RETRACTED in OpenAlex."
    return out


def verify_reference(reference: str) -> dict[str, Any]:
    try:
        result = _verify.verify_reference(reference)
        result["ok"] = True
        return result
    except SourceError as exc:
        return {"ok": False, "error": str(exc)}


def find_related(doi: str, *, limit: int = 8, relation: str = "related") -> dict[str, Any]:
    doi_n = normalize_doi(doi or "")
    if not doi_n:
        return {"ok": False, "error": "Provide the DOI of a known seed paper."}
    relation = (relation or "related").lower().strip()
    try:
        seed = openalex.get_by_doi(doi_n)
    except SourceError as exc:
        return {"ok": False, "error": str(exc)}
    if not seed:
        return {
            "ok": True,
            "found_seed": False,
            "seed_doi": doi_n,
            "note": "Seed DOI not found in OpenAlex; cannot expand from an unverified paper.",
        }
    try:
        if relation == "citing":
            sid = openalex.short_id(seed.source_id)
            papers = openalex.citing_works(sid, limit=limit) if sid else []
        else:
            relation = "related"
            found, _ = openalex.search(seed.title, limit=limit + 1)
            papers = [p for p in found if normalize_doi(p.doi or "") != doi_n][:limit]
    except SourceError as exc:
        return {"ok": False, "error": str(exc)}

    return {
        "ok": True,
        "found_seed": True,
        "seed_doi": doi_n,
        "seed_title": seed.title,
        "relation": relation,
        "returned": len(papers),
        "papers": [p.to_dict() for p in papers],
    }


def sources_status() -> dict[str, Any]:
    checks = {
        "openalex": lambda: openalex.search("test", limit=1),
        "europepmc": lambda: europepmc.search("test", limit=1),
        "crossref": lambda: crossref.search("test", limit=1),
    }
    status: dict[str, bool] = {}
    for name, probe in checks.items():
        try:
            probe()
            status[name] = True
        except Exception:
            status[name] = False
    return {
        "ok": True,
        "sources": status,
        "llm_configured": bool(os.getenv("OPENAI_API_KEY")),
        "contact_email_set": bool(os.getenv("SCHOLAR_CONTACT_EMAIL")),
        "note": "Booleans only — no secret values are ever returned.",
    }
