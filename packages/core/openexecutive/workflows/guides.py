"""Guides that built-in workflow steps follow.

A guide is a shipped knowledge doc (``knowledge/builtin/<area>/<name>.md``)
that says how a piece of work is done: the board deck's sections, the MBR's
order, the OKR rules. A workflow step that follows one gets its text appended
to the step's prompt. The same docs are in the knowledge library, so the
specialists also find them through retrieval.

A missing or unreadable guide falls back to the step's own prompt plus
retrieval: a workflow never fails because a guide is gone.
"""
from __future__ import annotations

import logging
from pathlib import Path

from openexecutive.knowledge.loader import BUILTIN_KNOWLEDGE_PATH

logger = logging.getLogger(__name__)

# Shipped notes on companies that failed are not guides.
_NOT_GUIDES = frozenset({"failures"})


def guide_path(name: str, root: Path | None = None) -> Path | None:
    """The shipped knowledge doc named `name`, or None when there is none."""
    base = root if root is not None else BUILTIN_KNOWLEDGE_PATH
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    if not base.is_dir():
        return None
    for area in sorted(p for p in base.iterdir() if p.is_dir()):
        if area.name in _NOT_GUIDES:
            continue
        path = area / f"{name}.md"
        if path.is_file():
            return path
    return None


def load_guide(name: str) -> str:
    """The text of the guide named `name`, or "" when there is none."""
    try:
        path = guide_path(name)
        if path is None:
            logger.info("Workflow guide %r not found; step runs without it", name)
            return ""
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        # A guide is help, never a dependency: whatever goes wrong reading
        # one, the step still runs on its own prompt.
        logger.exception("Workflow guide %r failed to load; step runs without it", name)
        return ""


def guide_clause(body: str, instruction: str) -> str:
    """Prompt suffix asking a step to follow `body`; "" when there is no guide."""
    if not body.strip():
        return ""
    return f"\n\n{instruction}:\n\n{body}"
