"""ZONE — Scholar Agent tools.  ★ WRITE THESE ★

Each tool is a typed ``@tool`` function whose JSON schema is DERIVED from its
signature + docstring (see ``tool_engine.py``). Every tool returns real records
retrieved from a keyless scholarly API (OpenAlex / Europe PMC / Crossref) via the
``scholar`` domain package — or an explicit error/empty result. No tool ever
invents a paper, DOI, author, or abstract.

This agent needs **no credentials of its own**: the scholarly APIs are public and
keyless, so ``CONFIG`` carries no secrets. (An LLM key is read by the frozen loop,
not here.) The optional ``SCHOLAR_CONTACT_EMAIL`` env var only tunes API etiquette.
"""
from __future__ import annotations

import inspect
from typing import Annotated, Any, Callable

from .scholar import api
from .tool_engine import collect_tools, tool

# No credentials required — the scholarly sources are keyless. Left intentionally
# empty; anything placed here would be baked into the tools and hidden from the LLM.
CONFIG: dict[str, Any] = {}


def build_tools(config: dict[str, Any]) -> list[Callable[..., dict[str, Any]]]:
    """Define the Scholar Agent's tools. ``config`` is unused (no secrets needed)."""

    @tool
    def search_papers(
        *,
        query: Annotated[str, "Topic or research question, e.g. 'CRISPR off-target effects in T cells'."],
        limit: Annotated[int, "Max papers to return (1-25)."] = 8,
        from_year: Annotated[int, "Only papers published in/after this year. 0 = no lower bound."] = 0,
        to_year: Annotated[int, "Only papers published in/before this year. 0 = no upper bound."] = 0,
        open_access_only: Annotated[bool, "If true, return only open-access papers."] = False,
        source: Annotated[
            str,
            "Database: 'openalex' (default, all fields), 'europepmc' (biomedical/clinical), or 'crossref'.",
        ] = "openalex",
    ) -> dict[str, Any]:
        """Search scholarly databases for REAL, citable papers matching a query; returns normalized records with DOIs, links, abstracts, and retraction flags."""
        return api.search(
            query,
            limit=max(1, min(int(limit), 25)),
            from_year=int(from_year or 0),
            to_year=int(to_year or 0),
            open_access_only=bool(open_access_only),
            source=source,
        )

    @tool
    def get_paper_by_doi(
        *, doi: Annotated[str, "A DOI, with or without the https://doi.org/ prefix."]
    ) -> dict[str, Any]:
        """Fetch authoritative metadata for one paper by DOI (title, authors, year, venue, abstract, retraction status). Use to ground details before citing a specific work."""
        return api.get_by_doi(doi)

    @tool
    def verify_citation(
        *,
        reference: Annotated[str, "A citation string, paper title, or DOI to check for existence."],
    ) -> dict[str, Any]:
        """Verify whether a reference points to a REAL work: checks a DOI against Crossref + OpenAlex, or looks up a title; flags fabricated or retracted references. Use to check citations the user or another model produced."""
        return api.verify_reference(reference)

    @tool
    def find_related_works(
        *,
        doi: Annotated[str, "DOI of a known seed paper."],
        limit: Annotated[int, "Max works to return (1-25)."] = 8,
        relation: Annotated[str, "'related' (topically similar) or 'citing' (works that cite the seed)."] = "related",
    ) -> dict[str, Any]:
        """Expand a search from a known paper (by DOI): find topically-related works or works that cite it, via OpenAlex. Useful for snowballing a literature review from a seed paper."""
        return api.find_related(doi, limit=max(1, min(int(limit), 25)), relation=relation)

    @tool
    def sources_status() -> dict[str, Any]:
        """Report which scholarly sources are currently reachable and whether an LLM is configured. Returns booleans only — never any secret values."""
        return api.sources_status()

    return [search_papers, get_paper_by_doi, verify_citation, find_related_works, sources_status]


# Assemble the schemas + registry the engine consumes, from the tools above.
# One source of truth: the schema for each tool is derived from its function.
TOOL_SCHEMAS, TOOL_REGISTRY = collect_tools(build_tools(CONFIG))


# --- The alignment check (safety net for hand-written schemas) ------------
# Unchanged frozen plumbing from the skeleton: validates schemas <-> functions.

def validate_tool_registry(
    schemas: list[dict[str, Any]] | None = None,
    registry: dict[str, Callable[..., dict[str, Any]]] | None = None,
) -> None:
    """Fail fast if schemas and functions disagree. Called by serve.create_app.

    For ``@tool`` tools the schema is derived from the signature, so this always
    passes; it still guards any HAND-WRITTEN schema or a registry assembled by hand.
    Raises ValueError listing ALL problems; returns None when everything aligns.
    """
    schemas = TOOL_SCHEMAS if schemas is None else schemas
    registry = TOOL_REGISTRY if registry is None else registry

    problems: list[str] = []
    schema_names: list[str] = []

    for schema in schemas:
        fn_spec = schema.get("function") or {}
        name = str(fn_spec.get("name") or "")
        if not name:
            problems.append("a schema entry is missing function.name")
            continue
        schema_names.append(name)

        params = fn_spec.get("parameters") or {}
        props = set((params.get("properties") or {}).keys())
        required = set(params.get("required") or [])

        fn = registry.get(name)
        if fn is None:
            problems.append(f"[{name}] schema has no function in TOOL_REGISTRY")
            continue

        sig = inspect.signature(fn)
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
            continue  # function opts out of strict checks via **kwargs

        fn_params = {
            n: p
            for n, p in sig.parameters.items()
            if p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
        }
        fn_required = {n for n, p in fn_params.items() if p.default is inspect.Parameter.empty}

        # schema -> function
        for prop in sorted(props):
            if prop not in fn_params:
                problems.append(f"[{name}] schema property '{prop}' is not a parameter of {fn.__name__}()")
        for prop in sorted(props - required):
            if prop in fn_params and fn_params[prop].default is inspect.Parameter.empty:
                problems.append(f"[{name}] optional property '{prop}' must have a default in {fn.__name__}()")
        # function -> schema
        for pname in sorted(fn_params):
            if pname not in props:
                problems.append(f"[{name}] {fn.__name__}() parameter '{pname}' is not declared in the schema")
        for pname in sorted(fn_required):
            if pname not in required:
                problems.append(f"[{name}] {fn.__name__}() requires '{pname}' but the schema does not mark it required")

    for name in registry:
        if name not in schema_names:
            problems.append(f"[{name}] function in TOOL_REGISTRY has no schema in TOOL_SCHEMAS")

    if problems:
        raise ValueError("Tool schema/function alignment failed:\n  - " + "\n  - ".join(problems))
