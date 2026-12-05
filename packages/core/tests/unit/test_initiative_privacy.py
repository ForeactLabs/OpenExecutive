"""An initiative that came up in one person's own chat is theirs alone until
they share it: it is read back to them only, and the team's stay the team's."""
from __future__ import annotations

from pathlib import Path

import pytest

from openexecutive.memory import episodic


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "episodic.db"
    episodic.initialize_db(path)
    return path


def _titles(rows: list[episodic.Initiative]) -> set[str]:
    return {r.title for r in rows}


def test_private_initiative_is_read_only_by_its_person(db: Path) -> None:
    episodic.store_initiative("Team launch", "active", "the launch", db_path=db)
    episodic.store_initiative("Project Falcon", "active", "quiet talks", db_path=db, private_to_person_id=7)

    assert _titles(episodic.get_active_initiatives(db_path=db)) == {"Team launch"}
    assert _titles(episodic.get_active_initiatives(db_path=db, reader=8)) == {"Team launch"}
    assert _titles(episodic.get_active_initiatives(db_path=db, reader=7)) == {"Team launch", "Project Falcon"}
    assert _titles(episodic.list_initiatives(db_path=db)) == {"Team launch"}
    assert _titles(episodic.get_recent_initiatives(db_path=db, reader=8)) == {"Team launch"}
    assert len(episodic.list_initiatives(db_path=db, everyone=True)) == 2

    falcon = next(i for i in episodic.list_initiatives(db_path=db, reader=7) if i.title == "Project Falcon")
    assert falcon.id is not None
    assert episodic.get_initiative(falcon.id, db_path=db) is None
    assert episodic.get_initiative(falcon.id, db_path=db, reader=8) is None
    assert episodic.get_initiative(falcon.id, db_path=db, reader=7) is not None


def test_prompt_block_keeps_private_ones_to_their_person(db: Path) -> None:
    episodic.store_initiative("Team launch", "active", "the launch", db_path=db)
    episodic.store_initiative("Project Falcon", "active", "quiet talks", db_path=db, private_to_person_id=7)

    assert "Falcon" not in episodic.format_for_prompt(db_path=db)
    assert "Team launch" in episodic.format_for_prompt(db_path=db)
    assert "Falcon" in episodic.format_own_for_prompt(7, db_path=db)
    assert "Team launch" not in episodic.format_own_for_prompt(7, db_path=db)
    assert episodic.format_own_for_prompt(8, db_path=db) == ""
    assert episodic.format_own_for_prompt(None, db_path=db) == ""


def test_same_title_in_two_private_chats_stays_apart(db: Path) -> None:
    episodic.store_initiative("Reorg", "active", "mine", db_path=db, private_to_person_id=7)
    episodic.store_initiative("Reorg", "paused", "theirs", db_path=db, private_to_person_id=8)

    seven = episodic.get_active_initiatives(db_path=db, reader=7)
    eight = episodic.get_active_initiatives(db_path=db, reader=8)
    assert [(i.status, i.summary) for i in seven] == [("active", "mine")]
    assert [(i.status, i.summary) for i in eight] == [("paused", "theirs")]


def test_team_initiative_stays_the_teams_when_updated_from_a_private_chat(db: Path) -> None:
    episodic.store_initiative("Team launch", "active", "the launch", db_path=db)
    episodic.store_initiative("Team launch", "paused", "don't tell sales yet", db_path=db, private_to_person_id=7)

    rows = episodic.list_initiatives(db_path=db, everyone=True)
    assert len(rows) == 1
    assert rows[0].private_to_person_id is None
    # The status moves; what was said in the private chat is not written in.
    assert (rows[0].status, rows[0].summary) == ("paused", "the launch")


def test_own_row_wins_over_a_team_row_of_the_same_title(db: Path) -> None:
    episodic.store_initiative("Acme renewal", "active", "mine", db_path=db, private_to_person_id=7)
    episodic.store_initiative("Acme renewal", "active", "the team's", db_path=db)
    episodic.store_initiative("Acme renewal", "paused", "letting it lapse", db_path=db, private_to_person_id=7)

    [team] = episodic.list_initiatives(db_path=db)
    assert (team.status, team.summary) == ("active", "the team's")
    [mine] = [i for i in episodic.list_initiatives(db_path=db, reader=7) if i.private_to_person_id == 7]
    assert (mine.status, mine.summary) == ("paused", "letting it lapse")


def test_share_and_take_back(db: Path) -> None:
    episodic.store_initiative("Project Falcon", "active", "quiet talks", db_path=db, private_to_person_id=7)
    falcon = episodic.list_initiatives(db_path=db, reader=7)[0]
    assert falcon.id is not None

    # Not theirs to share.
    assert episodic.share_initiative(falcon.id, shared=True, person_id=8, db_path=db) is None
    shared = episodic.share_initiative(falcon.id, shared=True, person_id=7, db_path=db)
    assert shared is not None and shared.private_to_person_id is None
    assert _titles(episodic.get_active_initiatives(db_path=db, reader=8)) == {"Project Falcon"}

    # Only the person who shared it takes it back.
    assert episodic.share_initiative(falcon.id, shared=False, person_id=8, db_path=db) is None
    back = episodic.share_initiative(falcon.id, shared=False, person_id=7, db_path=db)
    assert back is not None and back.private_to_person_id == 7
    assert episodic.get_active_initiatives(db_path=db, reader=8) == []


def test_sharing_folds_into_the_teams_running_row_of_the_same_title(db: Path) -> None:
    episodic.store_initiative("Reorg", "active", "mine", db_path=db, private_to_person_id=7)
    mine = episodic.list_initiatives(db_path=db, reader=7)[0]
    episodic.store_initiative("Reorg", "paused", "the team's", db_path=db)
    assert mine.id is not None

    shared = episodic.share_initiative(mine.id, shared=True, person_id=7, db_path=db)
    rows = episodic.list_initiatives(db_path=db, everyone=True)
    assert shared is not None and len(rows) == 1
    # The team's row stands as the team has it.
    assert (rows[0].status, rows[0].summary, rows[0].private_to_person_id) == ("paused", "the team's", None)


def test_sharing_leaves_a_completed_team_row_alone(db: Path) -> None:
    episodic.store_initiative("Q3 hiring plan", "active", "mine", db_path=db, private_to_person_id=7)
    mine = episodic.list_initiatives(db_path=db, reader=7)[0]
    episodic.store_initiative("Q3 hiring plan", "completed", "done last week", db_path=db)
    assert mine.id is not None

    shared = episodic.share_initiative(mine.id, shared=True, person_id=7, db_path=db)
    assert shared is not None and shared.id == mine.id and shared.shared_by_person_id == 7
    by_status = {i.status: i.summary for i in episodic.list_initiatives(db_path=db)}
    assert by_status == {"completed": "done last week", "active": "mine"}
    assert episodic.share_initiative(mine.id, shared=False, person_id=7, db_path=db) is not None


def test_own_projects_reach_the_prompt_only_in_their_own_conversation(
    db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from openexecutive.orchestrator import executive, fact_tools

    monkeypatch.setattr(episodic, "DB_PATH", db)
    episodic.store_initiative("Project Falcon", "active", "quiet talks", db_path=db, private_to_person_id=7)

    monkeypatch.setattr(fact_tools, "own_chat_person", lambda session: 7)
    assert "Project Falcon" in executive._with_own_projects("Active initiatives:\n- Team launch", object())
    # A shared chat, a channel, an email: nobody's own conversation.
    monkeypatch.setattr(fact_tools, "own_chat_person", lambda session: None)
    assert executive._with_own_projects("team", object()) == "team"


def test_a_team_initiative_from_before_cannot_be_taken_private(db: Path) -> None:
    episodic.store_initiative("Team launch", "active", "the launch", db_path=db)
    row = episodic.list_initiatives(db_path=db)[0]
    assert row.id is not None
    assert episodic.share_initiative(row.id, shared=False, person_id=7, db_path=db) is None


@pytest.mark.asyncio
async def test_extraction_keeps_what_it_finds_to_the_chats_person(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int | None] = []

    async def fake(user_message: str, assistant_response: str, db_path: Path, session_id: str) -> None:
        seen.append(episodic._extraction_owner.get())
        episodic._store_item(
            episodic._INITIATIVES, {"title": "Project Falcon", "summary": "quiet talks"},
            session_id=session_id, db_path=db_path,
        )

    monkeypatch.setattr(episodic, "_extract_and_store", fake)
    monkeypatch.setattr(episodic, "_principal_person_id", lambda: 7)
    await episodic.extract_and_store("u", "a", db_path=db, private_to_person_id=7)

    assert seen == [7]
    assert episodic._extraction_owner.get() is None
    assert episodic.get_active_initiatives(db_path=db) == []
    assert _titles(episodic.get_active_initiatives(db_path=db, reader=7)) == {"Project Falcon"}
