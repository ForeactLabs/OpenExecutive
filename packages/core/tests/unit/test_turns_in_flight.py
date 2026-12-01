"""A chat turn cut off by a restart leaves the person's message and a short
"restarted" reply in its chat (memory/turns_in_flight.py)."""
from collections.abc import Iterator
from pathlib import Path

import pytest

from openexecutive.memory import turns_in_flight
from openexecutive.memory.episodic import initialize_db
from openexecutive.memory.session_store import create_session, load_messages


@pytest.fixture(autouse=True)
def _fresh_process() -> Iterator[None]:
    yield
    turns_in_flight._running.clear()


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test.db"
    initialize_db(db_path)
    create_session("s1", "Mail merge", "2026-12-01T00:00:00", caller_person_id=1, db_path=db_path)
    return db_path


def test_a_turn_cut_off_by_a_restart_is_saved_with_a_restarted_reply(db: Path) -> None:
    turns_in_flight.started("t1", "s1", "send the merge to the 256", person_id=12, sender_surface="host", db_path=db)
    # The process went away here: the row stays, nothing else ran.

    assert turns_in_flight.recover(db_path=db) == 1

    msgs = load_messages("s1", db_path=db)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[0]["content"] == "send the merge to the 256"
    assert msgs[1]["content"] == turns_in_flight.RESTARTED_REPLY
    assert msgs[1]["stopped"] is True
    # Saved once: the next start finds nothing.
    assert turns_in_flight.recover(db_path=db) == 0
    assert len(load_messages("s1", db_path=db)) == 2


def test_a_turn_that_ended_leaves_nothing_to_recover(db: Path) -> None:
    turns_in_flight.started("t2", "s1", "hello", db_path=db)
    assert turns_in_flight.running() >= 1
    turns_in_flight.ended("t2", db_path=db)

    assert turns_in_flight.recover(db_path=db) == 0
    assert load_messages("s1", db_path=db) == []


def test_running_counts_only_turns_still_being_answered(db: Path) -> None:
    before = turns_in_flight.running()
    turns_in_flight.started("t3", "s1", "a", db_path=db)
    turns_in_flight.started("t4", "s1", "b", db_path=db)
    assert turns_in_flight.running() == before + 2
    turns_in_flight.ended("t3", db_path=db)
    turns_in_flight.ended("t4", db_path=db)
    assert turns_in_flight.running() == before


def test_a_chat_deleted_since_is_skipped_and_cleared(db: Path) -> None:
    turns_in_flight.started("t5", "gone", "anything", db_path=db)

    assert turns_in_flight.recover(db_path=db) == 0
    assert turns_in_flight.recover(db_path=db) == 0


def test_recover_with_no_table_yet_saves_nothing(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    initialize_db(db_path)
    assert turns_in_flight.recover(db_path=db_path) == 0
