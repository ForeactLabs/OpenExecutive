"""Move a company's own playbooks into its documents, once.

Playbooks were retired: the shipped ones are now guides in the knowledge
library (``knowledge/builtin/<area>/``), and the know-how the Executive
picks up lives in learned skills ("How I do things"). A company that wrote or
changed playbooks kept them as files under ``company/skills/``. Those are its
own writing, so they move into ``company/docs/`` as ordinary documents; the
boot reconcile (``loader.reconcile_company_docs``) indexes them like any other
document. The old search index of playbooks is dropped.

Safe on every boot: once ``company/skills/`` is gone there is nothing to do.
A file that can't be moved stays where it is and is tried again next boot.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from openexecutive.knowledge.store import ChromaDBStore

logger = logging.getLogger(__name__)

# The search index the playbook tools read.
OLD_COLLECTION = "skills"

# In company/docs/: which documents came from the company's own copies of
# shipped playbooks, and which shipped ones it had hidden, so the workflows
# that follow them keep following what the company had (workflows/guides.py).
RECORD_NAME = ".retired-playbooks.json"


def read_record(docs_dir: Path) -> dict[str, Any]:
    """``{"followed": {name: document}, "hidden": [name, ...]}``; empty when none."""
    try:
        data = json.loads((docs_dir / RECORD_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"followed": {}, "hidden": []}
    followed = data.get("followed") if isinstance(data, dict) else None
    hidden = data.get("hidden") if isinstance(data, dict) else None
    return {
        "followed": {
            str(k): str(v) for k, v in (followed or {}).items() if isinstance(v, str)
        },
        "hidden": [str(h) for h in (hidden or []) if isinstance(h, str)],
    }


def _hidden_names(skills_dir: Path) -> list[str]:
    try:
        data = yaml.safe_load((skills_dir / ".hidden.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return []
    names = data.get("hidden") if isinstance(data, dict) else None
    return [str(n) for n in names or [] if isinstance(n, str)]

_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n+", re.S)
_TITLE = re.compile(r"^description:\s*(.+)$", re.M)


def _as_document(name: str, text: str) -> str:
    """The playbook's text without its header block, starting with a title."""
    description = ""
    match = _FRONTMATTER.match(text)
    if match:
        try:
            meta = yaml.safe_load(match.group(1))
        except yaml.YAMLError:
            meta = None
        if isinstance(meta, dict) and isinstance(meta.get("description"), str):
            description = " ".join(meta["description"].split())
        else:
            found = _TITLE.search(match.group(1))
            description = found.group(1).strip().strip("'\"") if found else ""
        text = text[match.end():]
    text = text.strip()
    if not text.startswith("# "):
        title = " ".join(name.replace("-", " ").replace("_", " ").split()).capitalize()
        lead = f"# {title}\n\n" + (f"{description}\n\n" if description else "")
        text = lead + text
    return text + "\n"


def _target(docs_dir: Path, stem: str, text: str) -> tuple[Path, bool]:
    """Where `stem`'s document goes: `stem`.md, or the first free
    `stem`-playbook[-N].md. True when one of those already holds `text` (an
    earlier boot wrote it but could not remove the playbook), so nothing is
    written twice."""
    n = 1
    while True:
        target = docs_dir / (
            f"{stem}.md" if n == 1 else f"{stem}-playbook.md" if n == 2 else f"{stem}-playbook-{n - 1}.md"
        )
        if not target.exists():
            return target, False
        try:
            if not target.is_symlink() and target.read_text(encoding="utf-8") == text:
                return target, True
        except (OSError, UnicodeDecodeError):
            pass
        n += 1


def move_company_playbooks(company_dir: Path) -> list[Path]:
    """Move every playbook under ``company_dir/skills`` into ``company_dir/docs``.

    Returns the documents written. ``company_dir/skills`` is removed once
    every playbook in it has moved.
    """
    skills_dir = company_dir / "skills"
    if not skills_dir.is_dir():
        return []
    docs_dir = company_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    record = read_record(docs_dir)
    record["hidden"] = sorted(set(record["hidden"]) | set(_hidden_names(skills_dir)))
    written: list[Path] = []
    left = 0
    for path in sorted(skills_dir.rglob("*.md")):
        # A link is not a playbook the company wrote: never read through one.
        if path.name.startswith(".") or path.is_symlink():
            continue
        try:
            document = _as_document(path.stem, path.read_text(encoding="utf-8"))
            target, already = _target(docs_dir, path.stem, document)
            if not already:
                target.write_text(document, encoding="utf-8")
            # Workflows that followed it (a built-in's guide the company had
            # changed, or a custom step naming its own) keep following this.
            record["followed"][path.stem] = target.name
            path.unlink()
            written.append(target)
        except Exception:
            left += 1
            logger.exception("Could not move playbook %s into documents; will retry", path)
    if record["followed"] or record["hidden"]:
        (docs_dir / RECORD_NAME).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if left == 0:
        # What is left is the list of hidden built-ins and empty folders.
        shutil.rmtree(skills_dir, ignore_errors=True)
    return written


def retire_playbooks(store: ChromaDBStore, company_dir: Path) -> int:
    """Move the company's playbooks into documents and drop the old index.

    Returns how many playbooks moved.
    """
    moved = move_company_playbooks(company_dir)
    if moved:
        logger.info(
            "Moved %d playbook(s) into company documents: %s",
            len(moved),
            ", ".join(p.name for p in moved),
        )
    try:
        if store.drop_collection(OLD_COLLECTION):
            logger.info("Dropped the old playbook search index")
    except Exception:
        logger.exception("Could not drop the old playbook search index")
    return len(moved)
