"""people.you: the reader reads "you", never their own name."""

from __future__ import annotations

import pytest

from openexecutive.people.you import is_reader, names_of, to_reader

RUFUS = names_of("Rufus")
DANA = names_of("Dana Lee")


@pytest.mark.parametrize(
    ("text", "reader", "want"),
    [
        ("Call to Rufus", RUFUS, "Call to you"),
        ("My call to Rufus ended, but I didn't hear how it went.", RUFUS,
         "My call to you ended, but I didn't hear how it went."),
        ("Your call with Rufus ended.", RUFUS, "Your call ended."),
        ("Rufus", RUFUS, "You"),
        ("Rufus's words", RUFUS, "Your words"),
        ("Notes on Rufus's plan", RUFUS, "Notes on your plan"),
        ("Rufus asked for the deck.", RUFUS, "You asked for the deck."),
        ("Rufus is out today", RUFUS, "You are out today"),
        ("Calling Rufus", RUFUS, "Calling you"),
        ("Text from Rufus", RUFUS, "Text from you"),
        ("Texted Dana from your phone.", DANA, "Texted you from your phone."),
        ("Meeting with Dana Lee and Sam", DANA, "Meeting with you and Sam"),
        ("Dana Lee's report", DANA, "Your report"),
        # A bare verb mid-sentence takes an object.
        ("I'll call Rufus at 9.", RUFUS, "I'll call you at 9."),
        # A command keeps the name; the sentence after it still changes.
        ("Reply to Rufus. Sam emailed Rufus.", RUFUS, "Reply to Rufus. Sam emailed you."),
        ("Email to Rufus", RUFUS, "Email to you"),
    ],
)
def test_the_reader_reads_you(text: str, reader: tuple[str, ...], want: str) -> None:
    assert to_reader(text, reader) == want


@pytest.mark.parametrize(
    ("text", "reader"),
    [
        # Someone else with the same first name, or a longer full name.
        ("Call to Dana Kim", DANA),
        ("Call to Rufus Smith", RUFUS),
        ("Email Dana Lee Park", DANA),
        # A command opening a line stays a command about them.
        ("Ask Rufus", RUFUS),
        ("Email Rufus the deck", RUFUS),
        ("Done. Ask Dana for the file", DANA),
        # Any command, wherever the name sits in it.
        ("Follow up with Rufus", RUFUS),
        ("Reply to Rufus about the invoice", RUFUS),
        ("Send the deck to Rufus", RUFUS),
        ("Please send Rufus's deck to Sam.", RUFUS),
        # A longer name, or the name inside an address.
        ("Rufusson called", RUFUS),
        ("Email to rufus@example.com", RUFUS),
        # Not the reader at all.
        ("Call to Sam", RUFUS),
        # A name mid-sentence as the subject of a present-tense verb is left
        # alone rather than guessed at.
        ("Then Rufus wants the deck", RUFUS),
    ],
)
def test_other_names_and_unsure_places_stay(text: str, reader: tuple[str, ...]) -> None:
    assert to_reader(text, reader) == text


def test_no_reader_changes_nothing() -> None:
    assert to_reader("Call to Rufus", ()) == "Call to Rufus"
    assert names_of("") == ()
    assert names_of("Dana Lee") == ("Dana Lee", "Dana")


def test_is_reader() -> None:
    assert is_reader("dana", DANA)
    assert is_reader(" Dana  Lee ", DANA)
    assert not is_reader("Sam", DANA)
