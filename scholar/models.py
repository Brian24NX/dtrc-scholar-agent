"""Normalized data model shared across every scholarly source.

A ``Paper`` is only ever constructed from a real API record, never from
model-generated text — that is the anti-fabrication guarantee in code form.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Paper:
    """A single work, normalized from OpenAlex / Europe PMC / Crossref."""

    source: str  # "openalex" | "europepmc" | "crossref"
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None  # bare DOI, e.g. "10.1038/nbt.3437"
    pmid: str | None = None
    url: str | None = None  # canonical landing page
    oa_url: str | None = None  # open-access full text, when known
    abstract: str | None = None
    cited_by_count: int | None = None
    is_open_access: bool | None = None
    is_retracted: bool = False
    type: str | None = None
    source_id: str | None = None  # native id in the originating source

    def doi_url(self) -> str | None:
        return f"https://doi.org/{self.doi}" if self.doi else None

    def best_link(self) -> str | None:
        """Prefer a resolvable DOI, then OA full text, then landing page."""
        return self.doi_url() or self.oa_url or self.url

    def short_authors(self) -> str:
        if not self.authors:
            return ""
        if len(self.authors) == 1:
            return self.authors[0]
        return f"{self.authors[0]} et al."

    def citation(self) -> str:
        """A plain reference string built only from retrieved metadata."""
        parts: list[str] = []
        who = self.short_authors()
        if who:
            parts.append(who)
        if self.year:
            parts.append(f"({self.year})")
        parts.append(self.title.rstrip("."))
        ref = " ".join(parts).strip()
        if self.venue:
            ref += f". {self.venue}"
        ref += "."
        link = self.doi_url()
        if link:
            ref += f" {link}"
        elif self.pmid:
            ref += f" PMID:{self.pmid}"
        elif self.url:
            ref += f" {self.url}"
        if self.is_retracted:
            ref = "[RETRACTED] " + ref
        return ref

    def to_dict(self, *, abstract_max_chars: int = 1500) -> dict:
        d = asdict(self)
        if self.abstract and len(self.abstract) > abstract_max_chars:
            d["abstract"] = self.abstract[:abstract_max_chars].rstrip() + " …"
        d["doi_url"] = self.doi_url()
        d["link"] = self.best_link()
        d["citation"] = self.citation()
        return d
