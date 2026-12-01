"""A main chat's notes about side chats (from the main chat that was taken
out) are set aside on start-up, so they no longer read as ordinary messages."""

import sqlite3
from pathlib import Path

from openexecutive.memory import episodic, session_store


def test_side_chat_notes_are_set_aside_and_the_rest_kept(tmp_path: Path) -> None:
    db = tmp_path / "e.db"
    episodic.initialize_db(db)
    session_store.create_session("main-1", "Ava", "2026-12-01T00:00:00+00:00", caller_person_id=1, db_path=db)
    session_store.save_message("main-1", "user", "Get three quotes", db_path=db)
    session_store.save_message("main-1", "assistant", "On it.", db_path=db)
    with sqlite3.connect(db) as conn:
        conn.execute("ALTER TABLE chat_messages ADD COLUMN note TEXT")
        conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, created_at, note) "
            "VALUES ('main-1', 'assistant', 'Finance: Quotes: 2 in', '2026-12-01T00:00:00+00:00', "
            "'{\"side_chat\": \"s1\"}')"
        )

    episodic.initialize_db(db)
    episodic.initialize_db(db)  # again: nothing left to move, nothing breaks

    contents = [m["content"] for m in session_store.load_messages("main-1", db_path=db)]
    assert contents == ["Get three quotes", "On it."]
    with sqlite3.connect(db) as conn:
        kept = conn.execute("SELECT content FROM chat_message_notes_set_aside").fetchall()
    assert kept == [("Finance: Quotes: 2 in",)]
