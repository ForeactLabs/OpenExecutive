"""Speak to the reader as "you", never by their own name.

Cards, Done for you rows, chat steps and notes name people: "Call to Dana",
"Texted Sam", "Dana's words". When the person named is the one reading,
that reads as if the app didn't know who they are. Every screen that shows
someone their own things passes its words through :func:`to_reader` with the
reader's names (:func:`names_of`), so "Call to Dana" reads "Call to you" for
Dana and stays "Call to Dana" for everyone else.

Words are kept with names and turned for each reader when shown, never
when written: the same card, row or step reads "you" to the person it names
and their name to everyone else. A model writing something more than one
person may read names people, and this does the rest.

Only what can safely change is changed: the name after a word that takes an
object ("to", "with", "Called"...), the name with "'s", the name opening a
sentence before a past-tense verb or is/was/has, and a line that is only the
name. A sentence that is a command ("Follow up with Dana", "Send the deck to
Dana") is left whole: said to Dana it would tell them to follow up with
themselves. So is one that already says "you" about someone else ("Dana
wrote to you"). Anything else keeps the name: a wrong "you" is worse than a name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

# Words after which a name is the object: "to Dana" -> "to you".
_BEFORE_OBJECT = (
    "to", "with", "from", "for", "by", "about", "at", "and", "or", "cc", "between",
    "called", "calling", "texted", "texting", "emailed", "emailing", "messaged", "messaging",
    "reminded", "reminding", "asked", "asking", "told", "telling", "invited", "inviting", "met", "meeting",
    "pinged", "nudged", "notified", "thanked", "reached", "updated", "briefed", "phoned", "rang", "answered",
)
# The same as a bare verb: an object only mid-sentence ("I'll call Dana").
# Opening a line it is a command ("Ask Dana"), which "Ask you" would turn on
# the reader, so there the name stays.
_BARE_VERBS = (
    "call", "text", "email", "message", "remind", "ask", "tell", "invite", "meet", "ping", "nudge",
    "notify", "thank", "reach", "update", "brief", "phone", "ring", "answer",
)
# A sentence opening with one of these is a command ("Reply to Dana"), and
# keeps every name. "please" too.
_COMMANDS = frozenset({
    "accept", "add", "answer", "approve", "arrange", "ask", "book", "brief", "call", "cancel", "cc",
    "chase", "check", "confirm", "connect", "contact", "decline", "draft", "email", "find", "follow",
    "forward", "get", "give", "help", "introduce", "invite", "let", "loop", "make", "meet", "message",
    "move", "notify", "nudge", "pay", "phone", "ping", "plan", "please", "prepare", "reach", "read",
    "remind", "reply", "respond", "review", "ring", "schedule", "see", "send", "set", "share", "sign",
    "speak", "talk", "tell", "text", "thank", "update", "write",
})
# ... unless it is one of these nouns before "to", "from" or "with": a title
# ("Call to Dana", "Text from Dana").
_TITLE_NOUNS = frozenset({"call", "text", "email", "message", "meeting", "chat", "note"})
# A sentence that already says "you" means someone else by it ("Dana wrote
# to you", on a card for the owner): it keeps every name.
_YOU = re.compile(r"\b(?:you|your|yours|yourself)\b", re.IGNORECASE)
_SENTENCES = re.compile(r"((?<=[.!?:])\s+|\n)")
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
        from openexecutive.people.store import get_person, list_people

        person = get_person(person_id)
        if person is None:
            return ()
        names = names_of(person.full_name)
        if not names:
            return ()
        # A first name someone else on People (contacts too) shares could be
        # either of them ("Calling Dana" for the contact Dana Kim, read by
        # Dana Lee): then only a full name counts, and a reader known by
        # that one name alone isn't matched at all.
        first = names[-1].casefold()
        shared = any(
            p.id != person_id and _clean(p.full_name).split(" ")[0].casefold() == first
            for p in list_people(include_contacts=True)
        )
    except Exception:  # noqa: BLE001 - words only: the name stays
        return ()
    if not shared:
        return names
    return names[:1] if len(names) > 1 else ()


def is_reader(name: str, reader: Iterable[str]) -> bool:
    """Whether ``name`` (as a feature stored it: "Dana", "Dana Lee") is the
    reader, by any of their names."""
    said = _clean(name).casefold()
    return bool(said) and any(said == n.casefold() for n in reader if n)


@lru_cache(maxsize=256)
def _patterns(names: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    # A name never the start of someone else's longer one ("Dana" for Dana
    # Lee, not in "Dana Kim"; "Rufus" not in "Rufus Smith").
    alts = [rf"{re.escape(n)}(?!\s+[A-Z][\w'-])" for n in names]
    name = rf"(?<![\w@.'’-])(?:{'|'.join(alts)})(?![\w@-])"
    objects = "|".join(_BEFORE_OBJECT)
    bare = "|".join(_BARE_VERBS)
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
        # 4: object of a bare verb, not opening a sentence (a command)
        re.compile(rf"\b(?P<w>(?i:{bare}))\s+{name}"),
    )


def _at_start(text: str, i: int) -> bool:
    before = text[:i].rstrip()
    return not before or before[-1] in ".!?:\n"


def _commands(sentence: str) -> bool:
    words = re.findall(r"[A-Za-z']+", sentence.casefold())
    if not words or words[0] not in _COMMANDS:
        return False
    return not (words[0] in _TITLE_NOUNS and len(words) > 1 and words[1] in ("to", "from", "with"))


def to_reader(text: str, reader: Iterable[str]) -> str:
    """``text`` as its reader should read it: their own name made "you"
    where that is safe. ``reader`` is :func:`names_of` the reader (empty:
    unchanged)."""
    names = tuple(n for n in reader if n)
    if not text or not names:
        return text
    if any(_clean(text) == n for n in names):
        return "You"
    # Sentence by sentence, keeping what parts them.
    return "".join(
        part if i % 2 or _commands(part) or _YOU.search(part) else _sentence(part, names)
        for i, part in enumerate(_SENTENCES.split(text))
    )


def _sentence(text: str, names: tuple[str, ...]) -> str:
    possessive, subject_be, subject_past, obj, bare_obj = _patterns(names)

    def own(m: re.Match[str]) -> str:
        return "Your" if _at_start(m.string, m.start("n")) else "your"

    out = possessive.sub(own, text)
    out = subject_be.sub(lambda m: f"You {_SUBJECT_VERBS[m.group('v')]}", out)
    out = subject_past.sub("You", out)
    out = obj.sub(lambda m: f"{m.group('w')} you", out)
    return bare_obj.sub(lambda m: m.group(0) if _at_start(m.string, m.start()) else f"{m.group('w')} you", out)
