# Repo Feedback

Friction and reproducible defects we hit while building on the WashU DTRC starter,
with repro steps, expected vs. actual behavior, environment, and suggested fixes.

**Environment for all repros:** macOS 14 (darwin, arm64), Python 3.12.12, zsh, a fresh
`python -m venv` per repo, network available.

Two repos are in play:

- **`washu-dev/agent-skeleton`** — the agent template we build on (the "starter repo").
  **All findings below are reproduced firsthand on a clean clone.**
- **`WUSTL-CSPL/AgenticNetwork`** — the deployment system (ADS + planner + example agents)
  our agent plugs into. Findings there are verified against the source; they matter because
  every cohort's agent must run in that system.

> **Filed / status:**
> - AgenticNetwork B1 (credentials & PII): https://github.com/WUSTL-CSPL/AgenticNetwork/issues/1
> - AgenticNetwork B2 (hardcoded lab-IP default): https://github.com/WUSTL-CSPL/AgenticNetwork/issues/2
> - agent-skeleton A1 + A2 (broken test command + `.env` gitignore): submitted as a **PR**
>   (branch `fix/env-gitignore-and-test-collection`) — pending WashU SSO authorization to push.
> - agent-skeleton A3 (committed `.pptx`): issue pending WashU SSO authorization.

---

## A. `washu-dev/agent-skeleton` (the starter)

### A1 — The documented test command runs zero tests; the natural fallback errors out  ·  **High**

The skeleton's "definition of done" includes running its tests, but the documented command
cannot work.

- **Where:** `README.md:181`, `CLAUDE.md:104` — both say
  `python -m pytest agent_skeleton/tests -q`.
- **Repro:**
  ```bash
  git clone https://github.com/washu-dev/agent-skeleton && cd agent-skeleton
  python -m venv .venv && . .venv/bin/activate && pip install -e . pytest
  python -m pytest agent_skeleton/tests -q      # documented command
  #   -> "no tests ran in 0.00s"   (silently collects nothing)
  python -m pytest tests -q                     # obvious fallback
  #   -> 14 errors: ModuleNotFoundError: No module named 'agent_skeleton'
  #      (and, with tests/__init__.py, "attempted relative import with no known parent package")
  ```
- **Expected:** the documented command runs the engine tests.
- **Actual:** there is no `agent_skeleton/` directory (the folder is `agent-skeleton`; tests
  live in `./tests`), so pytest collects nothing — a **silent no-op that looks like a pass**.
  Running `pytest tests` instead fails because pytest imports the repo-root `__init__.py`
  under the hyphenated folder name, and the editable-install finder is not on `sys.meta_path`
  under `python -m pytest`.
- **Fix (what we did in this repo):** collect tests by their installed import name and
  register the package for pytest. In `pyproject.toml`:
  ```toml
  [tool.pytest.ini_options]
  addopts = "--pyargs agent_skeleton.tests"
  ```
  plus a small `conftest.py` that loads `agent_skeleton` from `__init__.py` idempotently.
  With that, a plain `pytest` works from a fresh checkout regardless of the folder name.
  (Happy to submit this as a PR.)

### A2 — `.gitignore` does not ignore `.env`; secrets can be committed  ·  **Medium**

- **Where:** `.gitignore` contains only `__pycache__/  *.pyc  *.egg-info/  .venv/  .DS_Store`.
- **Repro:** `printf 'OPENAI_API_KEY=sk-real\n' > .env && git add -A && git status` → `.env`
  is **staged**. Nothing ignores it.
- **Expected:** following the template's own guidance ("leave any `.env`/config file out of what
  you send", `HACKATHON_CHEATSHEET.md`), a `.env` should be impossible to commit by accident.
- **Actual:** it commits cleanly — directly at odds with the rubric's "No API keys… committed."
- **Fix:** add `.env` and `.env.*` (with `!.env.example`) to `.gitignore`. Done in this repo.

### A3 — A binary slide deck is committed at the repo root  ·  **Low**

- **Where:** `Agent presentation.pptx` (note the space in the filename) is tracked at repo root.
- **Repro:** `git ls-files | grep pptx` → `Agent presentation.pptx`.
- **Expected:** a code template contains code/docs, not a binary deck; the space also trips up
  shell/tooling.
- **Fix:** remove it from git and add `*.pptx` to `.gitignore`.

### A4 — `pytest` is used in the docs but is not a declared dependency  ·  **Low**

- **Where:** `README.md:181`, `CLAUDE.md:104` invoke `pytest`; `pyproject.toml` declares only
  `a2a-sdk`, `openai`, `uvicorn`.
- **Fix:** add a `[project.optional-dependencies] test = ["pytest"]` extra and document
  `pip install -e ".[test]"`.

---

## B. `WUSTL-CSPL/AgenticNetwork` (the deployment system)

High-impact issues that affect every deployed agent. Verified against source at the cited
lines.

### B1 — Committed credentials/PII and no ignore rule for OAuth secrets  ·  **High (privacy/security)**

- `email_agent/email_agent.py:110` hardcodes a real address: `DEFAULT_EMAIL = "emailagent.cspl@gmail.com"`.
- `email_agent/email_agent.card.json` (skill `email/send` example) contains real personal
  addresses: *"Send the test email to wyy0115@outlook.com and tomsonlee13@gmail.com."*
- `email_agent/README.md` instructs creating `credentials.json` and `token.json` (real Google
  OAuth secrets) next to `email_agent.py`, yet **`email_agent/` has no `.gitignore`** and the
  **root `.gitignore` has no `token.json`/`credentials.json` rule** (verified: `grep -i
  token .gitignore` → nothing).
- **Repro:** `python3 email_agent.py google-auth` then `git status` → `token.json` shows as an
  untracked, commit-ready file.
- **Fix:** replace real addresses with `@example.com`; add `token.json`, `token.json.bak`,
  `credentials.json` to `.gitignore`.

### B2 — A private lab IP is the hardcoded default ADS address  ·  **High (setup-breaking off-LAN)**

- **Where:** `agent_directory_service/run_ads.sh:9-10`
  (`SERVER_ADDR="${ADS_SERVER_ADDR:-10.229.117.37:8888}"`), and the same IP as the default/example
  across agent CLIs and READMEs.
- **Repro:** on any non-WashU network, `agent_directory_service/run_ads.sh -start` (or an agent's
  `serve-a2a` without overriding the ADS address) → publish/discovery hangs/fails; `10.229.117.37`
  is unroutable.
- **Fix:** default to `localhost:8888`; keep the lab IP only as a documented example.

### B3 — Agent Card `url`s are unreachable; duplicate cards disagree on the endpoint  ·  **High**

- **Where:** `coding_agent/coding_agent.card.json:4` → `http://127.0.0.1:9106/`, but the ADS
  publish copy `agent_directory_service/configs/agent_cards/coding_agent.card.json:4` →
  `http://10.229.117.181:9106/` (and `planner_agent/configs/agent_cards/weather_agent.card.json:4`
  → yet another host). `scout_agent/README.md` itself notes peers publishing unreachable
  `127.0.0.1` URLs.
- **Impact:** the planner discovers one endpoint while the agent serves another; loopback URLs are
  unreachable from other hosts. Two–three divergent copies per agent = ambiguous source of truth.
- **Fix:** one canonical card per agent; set `url` from an env var / `--advertise-url` at publish
  time rather than committing a literal host.

### B4 — Default port collisions break single-host bring-up  ·  **Medium**

- **Where:** `geoSpatial_agent/geospatial_agent.py` and `intelligence_agent/intelligence_agent.py`
  both default to port **9105**; `disaster_response_agent` (9104) collides with `scout_agent`'s
  default (9104).
- **Repro:** start geospatial then intelligence on one machine with defaults → the second fails
  with `[Errno 48] address already in use`.
- **Fix:** assign each agent a unique default port.

### B5 — Skill-based discovery is effectively dead in ADS routing  ·  **Medium**

- **Where:** `agent_directory_service/services/directory/card_oasf_converter.py:22` —
  `KNOWN_OASF_SKILLS` maps a single skill (`image_classification`) that **no shipped card uses**,
  so `_ads_routing_skills_for_card` emits an empty `skills:[]` for every agent except a hardcoded
  `name == "email-agent"` special-case. Consequently `dirctl routing search --skill <x>` returns
  nothing for weather/calendar/coding/intelligence/etc.; discovery survives only via a
  routing-list-all + custom-tag post-filter fallback.
- **Fix:** populate the official-skill map from the cards' actual skill ids/tags, or drop the
  official-skill path and document tag-based discovery as the supported route.

### B6 — `dirctl` is a hard prerequisite with no install instructions  ·  **Medium (doc gap)**

- **Where:** `agent_directory_service/README.md:30` and `DETAILED_GUIDE.md:40` say `dirctl` "must
  be installed separately and available on PATH," but give only `command -v dirctl` to check it —
  no URL, package, or command. Its absence blocks every real-ADS operation.
- **Fix:** add an "Install dirctl" step with the concrete source (the `ghcr.io/agntcy/dir-ctl`
  image is referenced only in `scout_agent/README.md:237` — surface it where it's required).

### What passes cleanly (checked, not defects)

The ADS package installs, `pip check` is clean, its documented module entry points resolve, and
**46/47 tests pass (1 skipped)** out of the box; `scout_agent` installs and its CLI runs. No API
keys/tokens are committed to the AgenticNetwork repo or its git history.
