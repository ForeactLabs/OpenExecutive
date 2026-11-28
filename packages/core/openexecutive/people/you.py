"""Speak to the reader as "you", never by their own name.

Cards, Done for you rows, chat steps and notes name people: "Call to Dana",
"Texted Sam", "Dana's words". When the person named is the one reading,
that reads as if the app didn't know who they are. Every screen that shows
someone their own things passes its words through :func:`to_reader` with the
reader's names (:func:`names_of`), so "Call to Dana" reads "Call to you" for
Dana and stays "Call to Dana" for everyone else.

Text a model writes for one person gets :func:`reader_block` in its user
turn (and :data:`READER_RULE` in its constant system prompt), so it writes
"you" to begin with; :func:`to_reader` still catches what slips through, and
rows written before.

Only what can safely change is changed: the name after a word that takes an
object ("to", "with", "Called"...), the name with "'s", the name opening a
sentence before a past-tense verb or is/was/has, and a line that is only the
name. Anything else keeps the name: a wrong "you" is worse than a name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

# For a model's system prompt (constant): how to read ``reader_block``.
READER_RULE = (
    "When a <reader> is given, that is the person who will read what you write: speak to them as "
    "\"you\" and never by their own name (\"Your call ended\", not \"Rufus's call ended\" or "
    "\"Your call with Rufus ended\")."
)

# Words after which a name is the object: "to Dana" -> "to you".
_BEFORE_OBJECT = (
    "to", "with", "from", "for", "by", "about", "at", "and", "or", "cc", "between",
    "call", "called", "calling", "text", "texted", "texting", "email", "emailed", "emailing",
    "message", "messaged", "messaging", "remind", "reminded", "reminding", "ask", "asked", "asking",
    "tell", "told", "telling", "invite", "invited", "inviting", "meet", "met", "meeting",
    "ping", "pinged", "nudge", "nudged", "notify", "notified", "thank", "thanked", "reach", "reached",
    "update", "updated", "brief", "briefed", "phone", "phoned", "ring", "rang", "answer", "answered",
)
# A name opening a sentence, then one of these: "Dana asked" -> "You asked".
_SUBJECT_VERBS = {"is": "are", "was": "were", "has": "have"}
_IRREGULAR_PAST = (
    "said", "sent", "wrote", "made", "told", "set", "left", "met", "got", "took", "gave", "paid", "put",
    "read", "saw", "spoke", "came", "went", "began", "heard", "knew", "found", "kept", "brought", "chose",
    "did", "had", "won", "lost", "felt", "thought", "bought", "rang",
)


def _clean(name: str) -> str:
    return " ".join((name or "").split())


def names_of(full_name: str) -> tuple[str, ...]:
    """The ways a person's name shows in words: their full name, and their
    first name when the full name has more. Empty for no usable name."""
    full = _clean(full_name)
    if len(full) < 2:
        return ()
    first = full.split(" ")[0]
    return (full, first) if first != full and len(first) >= 2 else (full,)


def names_for(person_id: int | None) -> tuple[str, ...]:
    """:func:`names_of` for someone on People, or () when there is no one.
    Never raises."""
    if person_id is None:
        return ()
    try:
        from openexecutive.people.store import get_person

        person = get_person(person_id)
    except Exception:  # noqa: BLE001 - words only: the name stays
        return ()
    return names_of(person.full_name) if person is not None else ()


def is_reader(name: str, reader: Iterable[str]) -> bool:
    """Whether ``name`` (as a feature stored it: "Dana", "Dana Lee") is the
    reader, by any of their names."""
    said = _clean(name).casefold()
    return bool(said) and any(said == n.casefold() for n in reader if n)


@lru_cache(maxsize=256)
def _patterns(names: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    full, *rest = names
    alts = [re.escape(full)]
    # A first name alone, never the start of someone else's full name
    # ("Dana" for Dana Lee, not in "Dana Kim").
    alts += [rf"{re.escape(n)}(?!\s+[A-Z][\w'-])" for n in rest]
    name = rf"(?<![\w@.'’-])(?:{'|'.join(alts)})(?![\w@-])"
    objects = "|".join(_BEFORE_OBJECT)
    past = "|".join(_IRREGULAR_PAST)
    start = r"(?:^|(?<=[.!?:]\s)|(?<=\n))"
    return (
        # 0: possessive
        re.compile(rf"(?P<n>{name})(?:'s|’s)(?!\w)"),
        # 1: subject + is/was/has
        re.compile(rf"{start}{name}\s+(?P<v>is|was|has)\b"),
        # 2: subject + past tense
        re.compile(rf"{start}{name}(?=\s+(?:[a-z]+ed|{past})\b)"),
        # 3: object
        re.compile(rf"\b(?P<w>(?i:{objects}))\s+{name}"),
        # 4: "Your call with you" (a name made "you" after "your")
        re.compile(r"\b(?P<own>[Yy]our \w+) (?:with|to|from) you\b"),
    )


def _at_start(text: str, i: int) -> bool:
    before = text[:i].rstrip()
    return not before or before[-1] in ".!?:\n"


def to_reader(text: str, reader: Iterable[str]) -> str:
    """``text`` as its reader should read it: their own name made "you"
    where that is safe. ``reader`` is :func:`names_of` the reader (empty:
    unchanged)."""
    names = tuple(n for n in reader if n)
    if not text or not names:
        return text
    if any(_clean(text) == n for n in names):
        return "You"
    possessive, subject_be, subject_past, obj, doubled = _patterns(names)

    def own(m: re.Match[str]) -> str:
        return "Your" if _at_start(m.string, m.start("n")) else "your"

    out = possessive.sub(own, text)
    out = subject_be.sub(lambda m: f"You {_SUBJECT_VERBS[m.group('v')]}", out)
    out = subject_past.sub("You", out)
    out = obj.sub(lambda m: f"{m.group('w')} you", out)
    return doubled.sub(lambda m: m.group("own"), out) if out != text else out


def reader_block(names: Iterable[str]) -> str:
    """The reader, for a model's user turn (see :data:`READER_RULE`), or ""
    when there is none."""
    full = next((n for n in names if n), "")
    full = re.sub(r"[<>]", "", full)[:80]
    return f"<reader>{full}</reader>" if full else ""
