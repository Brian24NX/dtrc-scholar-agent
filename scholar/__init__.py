"""Scholar Agent domain layer — evidence-grounded literature retrieval.

Every record this package returns originates from a real scholarly API
(OpenAlex, Europe PMC, or Crossref). Nothing here is model-generated, which is
the agent's core anti-fabrication guarantee: the LLM can only cite what these
functions actually retrieved.

Framework-agnostic on purpose — no A2A, no LLM, no network framework. Uses only
the Python standard library so it installs and unit-tests with zero extra deps.
"""

__version__ = "0.1.0"
