"""Guarantee the ``agent_skeleton`` package is importable during tests.

This template maps the import package ``agent_skeleton`` to ``.`` (this folder,
named ``scholar-agent`` on disk). Depending on the pytest / editable-install
combination, ``import agent_skeleton`` can intermittently fail during collection
even though it works when serving. We register the package explicitly and
idempotently here, from this file's own directory, so ``pytest`` works from a
fresh checkout with no extra flags and regardless of the folder name.
"""

import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent

if "agent_skeleton" not in sys.modules:
    _init = _ROOT / "__init__.py"
    if _init.exists():
        _spec = importlib.util.spec_from_file_location(
            "agent_skeleton", _init, submodule_search_locations=[str(_ROOT)]
        )
        if _spec and _spec.loader:
            _module = importlib.util.module_from_spec(_spec)
            sys.modules["agent_skeleton"] = _module
            _spec.loader.exec_module(_module)
