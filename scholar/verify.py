"""Citation verification — the agent's anti-fabrication centerpiece.

Given a DOI, title, or free-text reference (e.g. one produced by another model),
check whether it corresponds to a REAL work, using authoritative databases. This
is what a general chatbot cannot do: it distinguishes real citations from
plausible-looking fabrications, and flags retractions.
"""

from __future__ import annotations

from typing import Any

from .sources import crossref, openalex
from .sources.base import SourceError, extract_doi, title_similarity


def verify_reference(reference: str) -> dict[str, Any]:
    ref = (reference or "").strip()
    result: dict[str, Any] = {
        "input": ref,
        "has_doi": False,
        "verified": False,
        "confidence": "low",
        "retracted": False,
        "match": None,
        "checked_sources": [],
        "explanation": "",
    }
    if not ref:
        result["explanation"] = "Empty reference; nothing to verify."
        return result

    doi = extract_doi(ref)
    if doi:
        result["has_doi"] = True
        cr = oa = None
        try:
            cr = crossref.get_by_doi(doi)
            result["checked_sources"].append("crossref")
        except SourceError:
            pass
        try:
            oa = openalex.get_by_doi(doi)
            result["checked_sources"].append("openalex")
        except SourceError:
            pass

        match = cr or oa
        if match:
            retracted = bool(oa and oa.is_retracted)
            result.update(
                verified=True,
                confidence="high",
                retracted=retracted,
                match=match.to_dict(),
            )
            note = f"DOI {doi} resolves to a real, indexed record."
            if retracted:
                note += " WARNING: this work is flagged as RETRACTED — do not cite it as valid evidence."
            result["explanation"] = note
        else:
            result["explanation"] = (
                f"DOI {doi} did NOT resolve in Crossref or OpenAlex. It may be "
                "fabricated, mistyped, or too new to be indexed. Do not present it as a real citation."
            )
        return result

    # No DOI: treat as a title / free-text reference and look it up by title.
    result["checked_sources"].append("openalex")
    try:
        papers, _ = openalex.search(ref, limit=3)
    except SourceError as exc:
        result["explanation"] = f"Could not reach a source to verify this reference: {exc}"
        return result

    if not papers:
        result["explanation"] = (
            "No matching work was found by title search. This reference may be "
            "inaccurate or fabricated; ask for a DOI to confirm it."
        )
        return result

    best = papers[0]
    similarity = title_similarity(ref, best.title)
    result["title_similarity"] = round(similarity, 3)
    if similarity >= 0.82:
        result.update(
            verified=True,
            confidence=("high" if similarity >= 0.9 else "medium"),
            retracted=best.is_retracted,
            match=best.to_dict(),
        )
        result["explanation"] = (
            f"Found a close title match (similarity {similarity:.2f}). Confirm the "
            "authors/year, and prefer citing by the DOI shown in the match."
        )
        if best.is_retracted:
            result["explanation"] += " WARNING: the matched work is flagged as RETRACTED."
    else:
        result.update(confidence="low", match=best.to_dict())
        result["explanation"] = (
            f"No strong match (best title similarity {similarity:.2f}). The closest "
            "indexed work is included for reference only; this citation could not be "
            "verified and may be fabricated."
        )
    return result
