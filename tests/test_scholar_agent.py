"""Tests for the Scholar Agent.

The important ones are OFFLINE and deterministic (no network), so they are safe
for CI and for graders: they exercise the anti-fabrication normalizer, the DOI/
title helpers, and tool-schema alignment. A couple of live smoke tests hit the
real APIs and are skipped unless SCHOLAR_RUN_NETWORK_TESTS=1.
"""

import os

import pytest

from agent_skeleton.prompt import normalize_result
from agent_skeleton.scholar import api
from agent_skeleton.scholar.models import Paper
from agent_skeleton.scholar.sources.base import (
    extract_doi,
    normalize_doi,
    reconstruct_abstract,
    title_similarity,
)
from agent_skeleton.tools import TOOL_REGISTRY, validate_tool_registry

RUN_NET = os.getenv("SCHOLAR_RUN_NETWORK_TESTS") == "1"


# --- helpers --------------------------------------------------------------

def test_normalize_doi_strips_prefixes():
    assert normalize_doi("https://doi.org/10.1038/NbT.3437") == "10.1038/nbt.3437"
    assert normalize_doi("doi:10.1/AbC") == "10.1/abc"
    assert normalize_doi("10.1/x.") == "10.1/x"


def test_extract_doi_from_prose():
    assert extract_doi("See Smith 2019, doi:10.1038/s41592-019-0666-6.") == "10.1038/s41592-019-0666-6"
    assert extract_doi("no doi here") is None


def test_title_similarity_bounds():
    assert title_similarity("CRISPR gene editing", "CRISPR gene editing") == pytest.approx(1.0)
    assert title_similarity("apples and oranges", "quantum chromodynamics") < 0.5


def test_reconstruct_abstract_orders_words():
    inv = {"Hello": [0], "brave": [2], "world": [1]}
    assert reconstruct_abstract(inv) == "Hello world brave"
    assert reconstruct_abstract(None) is None


def test_paper_citation_marks_retracted():
    p = Paper(source="openalex", title="A study", authors=["Doe J", "Roe R"], year=2021,
              venue="Nature", doi="10.1/x", is_retracted=True)
    cite = p.citation()
    assert cite.startswith("[RETRACTED]")
    assert "Doe J et al." in cite and "https://doi.org/10.1/x" in cite
    assert p.to_dict()["link"] == "https://doi.org/10.1/x"


# --- the anti-fabrication normalizer (core trust feature) -----------------

def _search_log(doi):
    return [{"name": "search_papers", "result": {"ok": True, "papers": [{"title": "Real", "doi": doi}]}}]


def test_normalize_flags_ungrounded_citation():
    tool_log = _search_log("10.1/real")
    raw = (
        '{"answer": "Finding [1] but also [2].",'
        ' "citations": [{"index":1,"title":"Real","doi":"10.1/real"},'
        '               {"index":2,"title":"Made up","doi":"10.2/FAKE"}],'
        ' "confidence": "high", "limitations": ""}'
    )
    out = normalize_result(raw, tool_log)
    by_index = {c["index"]: c for c in out["citations"]}
    assert by_index[1]["grounded"] is True
    assert by_index[2]["grounded"] is False            # DOI never returned by a tool
    assert out["confidence"] == "low"                  # forced down when fabrication suspected
    assert "fabricat" in out["limitations"].lower()
    assert "UNVERIFIED" in out["response_text"]


def test_normalize_citation_without_doi_is_grounded():
    out = normalize_result(
        '{"answer":"x [1]","citations":[{"index":1,"title":"No DOI work"}],"confidence":"medium"}',
        [],
    )
    assert out["citations"][0]["grounded"] is True
    assert out["confidence"] == "medium"


def test_normalize_malformed_json_falls_back_to_raw_text():
    out = normalize_result("the model just wrote prose", [{"name": "search_papers", "result": {}}])
    assert out["answer"] == "the model just wrote prose"
    assert out["citations"] == []
    assert out["tools_used"] == ["search_papers"]
    assert out["confidence"] == "low"


# --- tool wiring ----------------------------------------------------------

def test_tool_registry_aligned_and_complete():
    validate_tool_registry()  # raises if any schema/function disagree
    assert set(TOOL_REGISTRY) == {
        "search_papers", "get_paper_by_doi", "verify_citation",
        "find_related_works", "sources_status",
    }


def test_search_rejects_empty_query_offline():
    r = api.search("   ")
    assert r["ok"] is False and "query" in r["error"].lower()


def test_search_rejects_unknown_source_offline():
    r = api.search("anything", source="scopus")
    assert r["ok"] is False and "source" in r["error"].lower()


def test_get_by_doi_requires_doi_offline():
    assert api.get_by_doi("")["found"] is False


# --- live smoke tests (opt-in) --------------------------------------------

@pytest.mark.skipif(not RUN_NET, reason="set SCHOLAR_RUN_NETWORK_TESTS=1 to run live API tests")
def test_live_search_returns_real_papers():
    r = api.search("CRISPR off-target effects", limit=2)
    assert r["ok"] and r["returned"] >= 1
    assert all(p["title"] for p in r["papers"])


@pytest.mark.skipif(not RUN_NET, reason="set SCHOLAR_RUN_NETWORK_TESTS=1 to run live API tests")
def test_live_verify_real_and_fake_doi():
    assert api.verify_reference("10.1038/nature12373")["verified"] is True
    assert api.verify_reference("10.9999/fake.nonexistent.2020")["verified"] is False
