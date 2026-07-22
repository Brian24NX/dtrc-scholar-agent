"""Small runtime settings, read from the environment. No secrets live here.

The scholarly APIs are keyless, so this agent needs *no* credentials of its own;
the only optional knob is a contact email for the API "polite pools", which we
read from the environment so no personal address is ever committed to git.
"""

from __future__ import annotations

import os

from . import __version__

# Public project homepage, used only in the polite User-Agent string.
PROJECT_URL = "https://github.com/washu-dev/agent-skeleton"


def contact_email() -> str | None:
    """Optional email for OpenAlex/Crossref polite pools (faster, kinder rate limits).

    Unset by default; the agent still works via the common pool. Kept out of
    code so no personal address is committed.
    """
    email = os.getenv("SCHOLAR_CONTACT_EMAIL", "").strip()
    return email or None


def user_agent() -> str:
    base = f"scholar-agent/{__version__} (WashU DTRC AgenticNetwork; +{PROJECT_URL})"
    email = contact_email()
    return f"{base} mailto:{email}" if email else base


def http_timeout() -> float:
    try:
        return float(os.getenv("SCHOLAR_HTTP_TIMEOUT", "20"))
    except ValueError:
        return 20.0
