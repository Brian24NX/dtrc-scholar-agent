# Scholar Agent

**An evidence-grounded literature & citation agent for researchers.** It finds
*real* papers through free, keyless scholarly databases, synthesizes what they say
with verifiable citations, and **refuses to invent references it cannot resolve**.
Built on the WashU DTRC [`agent-skeleton`](https://github.com/washu-dev/agent-skeleton)
(Path A — an LLM tool loop) so it deploys directly into the AgenticNetwork.

> Ask it *"What does recent evidence say about continuous glucose monitoring in
> type 2 diabetes?"* and it returns a cited synthesis where every `[n]` maps to a
> real paper with a resolvable DOI — plus an honest note on confidence and gaps.

---

## 1. What research workflow does it improve?

The **literature triage → evidence synthesis → citation-checking** loop that starts
almost every research task. Instead of manually searching several databases, opening
dozens of tabs, skimming abstracts, and hand-checking that a reference actually exists,
a researcher asks one question and gets:

- a ranked set of **real** papers (title, authors, year, venue, DOI, link, abstract),
- a synthesized answer with **inline citations to those papers**, and
- an explicit statement of **confidence, gaps, and limitations**.

It also runs the reverse workflow — **verifying citations** — to catch fabricated or
retracted references before they end up in a manuscript, grant, or a student's notes.

## 2. Who at WashU would benefit?

Any evidence-driven researcher, but especially:

- **Faculty investigators & grad students** doing literature reviews, related-work
  sections, or grant background sections.
- **Clinician-researchers** on the Medical Campus (Europe PMC gives biomedical/PubMed
  coverage).
- **Librarians & research support staff** fielding "find me the evidence on X" requests.
- **Anyone reviewing AI-generated text** who needs to check whether cited papers are real
  (fabricated citations from general chatbots are a documented, growing problem).

## 3. What does it do that a general chatbot would not?

A general chatbot generates citations from memory and **routinely fabricates
plausible-looking DOIs, authors, and titles**. Scholar Agent does the opposite:

- **Retrieval-grounded, not memory-grounded.** Every paper comes from a live API call
  (OpenAlex / Europe PMC / Crossref). If the tools didn't return it, the agent won't cite it.
- **Mechanical anti-fabrication.** After the model writes its answer, `normalize_result`
  **cross-checks every cited DOI against the DOIs the tools actually returned** and flags
  any that weren't — a fabricated citation is caught in code, not just discouraged by a prompt.
- **Citation verification as a first-class skill.** Give it a DOI or reference and it tells
  you whether the work is real (checked against Crossref + OpenAlex) and whether it is **retracted**.
- **Current & verifiable.** Results reflect the live databases, and each citation is a
  clickable, resolvable DOI — not a hallucination.
- **Structured, reusable output** another agent or tool can consume (see below).

## 4. What is it designed to do well? (skills & example prompts)

| Skill (card id) | What it does | Try |
|---|---|---|
| `lit/search` | Find real papers on a topic; filters for year range, open-access, and database | *"Recent open-access papers on CRISPR off-target effects since 2021."* |
| `lit/synthesize` | Summarize the evidence with inline `[n]` citations + confidence + limitations | *"Summarize the evidence on intermittent fasting and insulin sensitivity, with citations."* |
| `lit/compare_evidence` | Compare what multiple papers say; surface agreements/contradictions | *"Do studies agree that vitamin D reduces respiratory infections? Compare them."* |
| `lit/verify_citation` | Check a DOI/title/reference for existence; flag fabricated or retracted | *"Is this real? 'Zhang & Lee (2020), Quantum transformers for genomics, Cell.'"* |
| `lit/find_related` | From a seed DOI, find related or citing works (snowballing) | *"Find papers that cite 10.1038/nbt.3437."* |
| `lit/status` | Report which sources are reachable / whether an LLM is configured (booleans only) | *"Are the scholarly sources reachable?"* |

All skills are **read-only** — the agent never sends email, writes files, or mutates
external state, so it needs no write-confirmation and carries no destructive risk.

## Input / output contract

- **Input:** a natural-language request (text). The A2A server also accepts
  `application/json`. No files required.
- **Output (dual-channel, every response):**
  - a **human-readable** message (`response_text`): the synthesis followed by a
    numbered **References** list, with any unverified citation marked `⚠ UNVERIFIED`;
  - a **machine-readable** structured artifact with a **stable shape**:

    ```json
    {
      "answer": "…synthesis with inline [1], [2] markers…",
      "citations": [
        {"index": 1, "title": "…", "authors": ["…"], "year": 2023,
         "doi": "10.…", "url": "https://doi.org/10.…", "grounded": true}
      ],
      "confidence": "high | medium | low",
      "limitations": "…caveats, gaps, coverage notes…",
      "tools_used": ["search_papers", "verify_citation"],
      "response_text": "…the human-readable message above…"
    }
    ```

  `grounded: false` on a citation means its DOI was **not** among the tool results —
  a fabrication signal — and forces `confidence` to `low`.

## 5. What tools, APIs, and data does it use?

- **OpenAlex** (`api.openalex.org`) — primary, all-field discovery; abstracts, citation
  counts, retraction flags, related/citing works. **Keyless.**
- **Europe PMC** (`ebi.ac.uk/europepmc`) — biomedical & life-sciences search with
  abstracts and PMIDs. **Keyless.**
- **Crossref** (`api.crossref.org`) — authoritative DOI registry, used to verify DOIs. **Keyless.**
- **An LLM** via the OpenAI **Chat Completions** standard (hosted OpenAI *or* a self-hosted
  vLLM via `OPENAI_BASE_URL`) — used only to plan tool calls and synthesize prose; **never**
  to supply citations.
- Internally: the agent's tools live in `tools.py`; the retrieval/verification logic is the
  dependency-light `scholar/` package (standard-library HTTP only). No other agents required.

## 6. Uncertainty, privacy, credentials & limitations

**Uncertainty.** Every answer carries a `confidence` label and a `limitations` field. When
tools return nothing, the agent says so and suggests better search terms rather than
guessing. Low-confidence title matches in verification are reported as such.

**No fabrication.** Citations are retrieval-grounded *and* cross-checked in code
(`normalize_result`); ungrounded DOIs are flagged and downgrade confidence. Retracted works
are surfaced with a warning.

**Privacy.** The only data leaving the machine is the user's search query/terms, sent to the
public scholarly APIs (and the query text to the LLM endpoint). No documents are uploaded, no
user identity is transmitted. The optional `SCHOLAR_CONTACT_EMAIL` (for API "polite pools")
is read from the environment so no personal address is committed.

**Credentials.** The scholarly APIs need **none**. The LLM key is read from `OPENAI_API_KEY`
(and optional `OPENAI_BASE_URL`) at runtime — never hard-coded, never logged, never returned
by any tool (`lit/status` returns booleans only). See `.env.example`; real secrets are
gitignored.

**Limitations.** The agent reasons over **titles and abstracts**, not full text, so it can
miss nuances inside a paper. Database coverage varies by field and recency; very new or
non-indexed work may not appear. It summarizes and locates evidence — it does **not** provide
medical, legal, or clinical advice, and its synthesis should be verified against the primary
sources it cites.

---

## Setup & run

Requires **Python ≥ 3.11**. From this folder:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .                       # installs a2a-sdk, openai, uvicorn
cp .env.example .env                   # then set OPENAI_API_KEY
```

**Verify it's wired correctly (no LLM, no network needed):**

```bash
python -m agent_skeleton.serve check   # "OK: tool schemas and functions are aligned."
```

**Run the agent (A2A server):**

```bash
python -m agent_skeleton.serve serve-a2a --host 0.0.0.0 --port 9107
# Agent card is served at  GET /.well-known/agent-card.json
# If behind NAT/LAN, advertise a reachable URL:
python -m agent_skeleton.serve serve-a2a --advertise-url http://<lan-ip>:9107/
```

**Validate the running endpoint from the AgenticNetwork ADS tooling** (optional, done by
the deploy team):

```bash
python -m agent_directory_service.scripts.validate_agent_endpoint \
  --card agent.card.json --skill lit/search \
  --prompt "Find recent papers on CRISPR off-target effects." \
  --endpoint http://127.0.0.1:9107/
```

> **Deployment note (ADS):** publishing the card into the shared directory is a deployment
> concern handled by the AgenticNetwork operators (out of scope for this template). The card's
> `url` defaults to `127.0.0.1:9107`; set the reachable address with `--advertise-url` at
> launch. No agent-side ADS code is required.

> **Troubleshooting:** the editable install maps the import name `agent_skeleton` to this
> folder. If `python -m agent_skeleton.serve …` ever reports `No module named 'agent_skeleton'`,
> just re-run `pip install -e .` in the active venv (a known fragility of the skeleton's
> self-referential editable mapping; a fresh install resolves it).

## Testing

```bash
pytest                                 # offline unit tests (anti-fabrication, helpers, wiring)
SCHOLAR_RUN_NETWORK_TESTS=1 pytest     # also runs live API smoke tests
```

The offline tests are deterministic and need no network or LLM. They cover the citation
grounding check, DOI/title helpers, and tool-schema alignment. (Tests are collected via
`--pyargs agent_skeleton.tests`, configured in `pyproject.toml`, so `pytest` works from a
fresh checkout regardless of the folder name.)

## Dependencies

- **Python packages:** `a2a-sdk[http-server]==0.3.2`, `openai>=1.40`, `uvicorn>=0.30`
  (declared in `pyproject.toml`; installed by `pip install -e .`). The `scholar/`
  retrieval layer uses only the Python standard library.
- **System binaries:** none.
- **Hardware:** none (no GPU / large-RAM needs). Uses a hosted or self-hosted LLM endpoint.
- **Network:** outbound HTTPS to `api.openalex.org`, `www.ebi.ac.uk`, `api.crossref.org`,
  and your LLM endpoint.

## Where to edit (Path A layout)

| File | Role |
|---|---|
| `tools.py` | the five `@tool` functions (schemas derived from signatures) |
| `prompt.py` | the anti-fabrication `SYSTEM_PROMPT` + `normalize_result` (grounding check) |
| `agent.card.json` | agent identity + the six advertised skills |
| `config.py` | name, default port (9107), model, `MAX_TOOL_STEPS` |
| `scholar/` | retrieval + verification domain package (sources, models, verify, api) |

Everything else is the skeleton's frozen A2A/engine plumbing.

## Repo feedback

Friction and reproducible bugs found in the starter repo — with repro steps, expected vs.
actual, and fixes — are in [`REPO_FEEDBACK.md`](REPO_FEEDBACK.md).
