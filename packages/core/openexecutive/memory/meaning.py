"""Match memory to a message by what it means, not only by shared words.

The facts block, the figures block and ``recall`` used to pick what bears on
a message by words in common, so "the house in December" missed a fact
called "Christmas house check-in". ``close_to`` scores each text against the
message with the same small embedding model the knowledge base already loads
(``knowledge.store._embedding_function``), so nothing new is downloaded or
paid for. A row counts as close at ``CLOSE_AT`` or above.

Each text's vector is kept in a small in-process cache keyed by its words,
so a turn embeds the message and only the rows it hasn't seen before. When
the model can't load or ``MEMORY_MEANING_MATCH`` is off, ``close_to`` returns
None and the callers keep matching by words alone: it never raises and never
holds a turn up.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from typing import Any

logger = logging.getLogger(__name__)

# Cosine similarity at or above which a row is about the message. Picked on
# real memory rows: "the house in December" / "Christmas house check-in" is
# 0.69, "when do we launch" / "launch date" 0.71, unrelated pairs under 0.2.
CLOSE_AT = 0.42
# Vectors kept per process: well over any one company's facts, figures and
# notes, at 384 floats each (about 1.5 KB).
_CACHE_MAX = 4000
_TEXT_MAX = 600

_lock = threading.Lock()
_cache: OrderedDict[str, list[float]] = OrderedDict()
# The embedder (texts -> vectors), set on first use; tests may replace it.
_embedder: Callable[[list[str]], Sequence[Sequence[float]]] | None = None
_failed = False


def enabled() -> bool:
    return os.environ.get("MEMORY_MEANING_MATCH", "true").strip().lower() not in {"0", "false", "no", "off"}


def _embed_fn() -> Callable[[list[str]], Sequence[Sequence[float]]] | None:
    global _embedder, _failed
    if _embedder is not None:
        return _embedder
    if _failed:
        return None
    try:
        from openexecutive.knowledge.store import _embedding_function

        _embedder = _embedding_function()
    except Exception:  # noqa: BLE001 - words alone still match
        _failed = True
        logger.warning("meaning: the embedding model couldn't load; matching by words only", exc_info=True)
        return None
    return _embedder


def _key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()


def _vectors(texts: list[str]) -> list[list[float]] | None:
    fn = _embed_fn()
    if fn is None:
        return None
    keys = [_key(t) for t in texts]
    with _lock:
        missing = [t for t, k in dict(zip(texts, keys, strict=True)).items() if k not in _cache]
    if missing:
        fresh = [[float(x) for x in v] for v in fn(missing)]
        with _lock:
            for text, vec in zip(missing, fresh, strict=True):
                _cache[_key(text)] = vec
            while len(_cache) > _CACHE_MAX:
                _cache.popitem(last=False)
    with _lock:
        out = []
        for k, t in zip(keys, texts, strict=True):
            cached = _cache.get(k)
            if cached is None:  # pushed out by a burst of new rows: embed it again
                cached = [float(x) for x in fn([t])[0]]
            else:
                _cache.move_to_end(k)
            out.append(cached)
    return out


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def close_to(query: str, texts: Sequence[str]) -> list[float] | None:
    """How close each of ``texts`` is to ``query`` in meaning (cosine, -1 to
    1), in order; None when meaning can't be scored (off, no model, nothing
    to score, or any error)."""
    query = " ".join((query or "").split())[:_TEXT_MAX]
    if not enabled() or not query or not texts:
        return None
    try:
        clipped = [" ".join((t or "").split())[:_TEXT_MAX] or "-" for t in texts]
        vecs = _vectors([query, *clipped])
        if vecs is None:
            return None
        q = vecs[0]
        return [_cosine(q, v) for v in vecs[1:]]
    except Exception:  # noqa: BLE001 - words alone still match
        logger.warning("meaning: scoring failed; matching by words only", exc_info=True)
        return None


def reset_for_tests(embedder: Any = None) -> None:
    """Forget cached vectors and use ``embedder`` (None: load the model)."""
    global _embedder, _failed
    with _lock:
        _cache.clear()
    _embedder = embedder
    _failed = False
