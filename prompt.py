"""ZONE 2 — System prompt + result normalization.  ★ WRITE THIS ★

The system prompt encodes the Scholar Agent's core promise: it only reports what
the tools actually retrieved, and it never invents citations. ``normalize_result``
enforces that promise mechanically — it cross-checks every DOI the model cited
against the DOIs the tools really returned this turn, and flags any that weren't.
"""
from __future__ import annotations

import json
from typing import Any

SYSTEM_PROMPT = (
    "You are Scholar Agent, a literature and citation assistant for academic researchers. "
    "You help with literature discovery, evidence synthesis, evidence comparison, and "
    "citation verification. You have tools that query real scholarly databases "
    "(OpenAlex, Europe PMC, Crossref).\n\n"
    "HARD RULES — follow them exactly:\n"
    "1. Cite ONLY works returned by your tools THIS conversation. Never invent or recall "
    "from memory a title, author, year, venue, DOI, or URL. If a tool did not return it, "
    "you may not cite it.\n"
    "2. Every claim you make about the literature must be attributable to a retrieved "
    "paper. Use inline markers [1], [2] that map to the `citations` array.\n"
    "3. If the tools return no results, or the evidence is thin or conflicting, SAY SO "
    "plainly. Do not fill gaps with guesses. Suggest better search terms instead.\n"
    "4. When asked to verify or check a citation, rely only on the verify_citation tool's "
    "output. Report clearly whether it is verified, unverified, or likely fabricated.\n"
    "5. Flag retracted papers explicitly and never present them as valid evidence.\n"
    "6. Distinguish what the sources say from your own interpretation, and note limitations "
    "(e.g., you read abstracts not full text; database coverage; ambiguity in the query).\n\n"
    "Prefer 2-4 focused tool calls (search, then verify or fetch specifics) over one broad "
    "call. Then produce your final answer.\n\n"
    "OUTPUT CONTRACT — return ONLY a valid JSON object (no prose outside it) with keys:\n"
    "  answer:      string. Human-readable synthesis with inline [n] citation markers.\n"
    "  citations:   array of objects {index:int, title, authors, year, doi, url}. Use ONLY "
    "papers returned by tools; copy their doi/url verbatim.\n"
    "  confidence:  one of \"high\", \"medium\", \"low\" — your confidence given the evidence found.\n"
    "  limitations: string. Caveats, gaps, or why confidence is not high.\n"
)


# --- Grounding cross-check (mechanical anti-fabrication) -------------------

def _iter_tool_papers(result: Any):
    """Yield every paper-like dict a tool returned (papers list, single paper, match)."""
    if not isinstance(result, dict):
        return
    if isinstance(result.get("papers"), list):
        for paper in result["papers"]:
            if isinstance(paper, dict):
                yield paper
    for key in ("paper", "match"):
        if isinstance(result.get(key), dict):
            yield result[key]


def _grounded_dois(tool_log: list[dict[str, Any]]) -> set[str]:
    dois: set[str] = set()
    for call in tool_log:
        for paper in _iter_tool_papers(call.get("result")):
            doi = (paper.get("doi") or "").strip().lower()
            if doi:
                dois.add(doi)
    return dois


def normalize_result(raw_text: str, tool_log: list[dict[str, Any]]) -> dict[str, Any]:
    """Coerce the model's final text into a stable, grounding-checked result dict.

    Always returns the same keys (answer, citations, confidence, limitations,
    tools_used, response_text) so downstream callers can rely on them.
    """
    text = (raw_text or "").strip()
    if text.startswith("```"):  # tolerate ```json fences
        text = text.strip("`")
        if "\n" in text:
            text = text.split("\n", 1)[1]

    data: dict[str, Any] = {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            data = parsed
    except (ValueError, TypeError):
        data = {}

    answer = str(data.get("answer") or raw_text or "").strip() or "(no answer produced)"
    confidence = str(data.get("confidence") or "").lower().strip()
    if confidence not in {"high", "medium", "low"}:
        confidence = "low"
    limitations = str(data.get("limitations") or "").strip()

    tools_used = data.get("tools_used")
    if not isinstance(tools_used, list):
        tools_used = [str(call.get("name")) for call in tool_log]
    tools_used = sorted({str(t) for t in tools_used})

    # --- Verify each cited DOI actually came from a tool result this turn. ---
    grounded = _grounded_dois(tool_log)
    raw_citations = data.get("citations") if isinstance(data.get("citations"), list) else []
    citations: list[dict[str, Any]] = []
    ungrounded = 0
    for item in raw_citations:
        if not isinstance(item, dict):
            continue
        doi = (item.get("doi") or "").strip().lower()
        # A citation is grounded if it has no DOI (some real works lack one) or its
        # DOI appears among the tool-returned DOIs. A DOI the tools never returned is
        # a fabrication signal.
        is_grounded = (not doi) or (doi in grounded)
        if doi and not is_grounded:
            ungrounded += 1
        entry = dict(item)
        entry["grounded"] = is_grounded
        citations.append(entry)

    if ungrounded:
        warn = (
            f"{ungrounded} cited DOI(s) were NOT among the works retrieved by the tools "
            "and may be fabricated; treat them with caution."
        )
        limitations = f"{limitations} {warn}".strip() if limitations else warn
        confidence = "low"

    # Human-readable message: the answer plus a references block built from the
    # (grounding-checked) citations, so the human channel is self-contained.
    response_text = answer
    if citations:
        lines = []
        for c in citations:
            idx = c.get("index")
            marker = f"[{idx}] " if idx is not None else "- "
            title = c.get("title") or "(untitled)"
            year = f" ({c['year']})" if c.get("year") else ""
            link = c.get("doi") and f"https://doi.org/{c['doi']}" or c.get("url") or ""
            flag = "" if c.get("grounded", True) else "  ⚠ UNVERIFIED"
            lines.append(f"{marker}{title}{year}. {link}{flag}".rstrip())
        response_text = f"{answer}\n\nReferences:\n" + "\n".join(lines)

    return {
        "answer": answer,
        "citations": citations,
        "confidence": confidence,
        "limitations": limitations,
        "tools_used": tools_used,
        # The executor uses response_text as the human-readable A2A message.
        "response_text": response_text,
    }
