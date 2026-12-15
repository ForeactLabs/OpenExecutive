"""upsert_person must not create a second active row with the same name."""
import asyncio
import json

from openexecutive.orchestrator import people_tools
from openexecutive.people import store as people_store


def test_create_with_existing_name_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("EPISODIC_DB_PATH", str(tmp_path / "e.db"))
    pid = people_store.upsert_person(full_name="Filipa Mota", role="CPO")
    out = json.loads(asyncio.run(people_tools.handle_upsert_person({"full_name": " filipa mota "})))
    assert "already exists" in out["error"] and str(pid) in out["error"]
    assert len(people_store.list_people()) == 1


def test_update_by_person_id_still_works(tmp_path, monkeypatch):
    monkeypatch.setenv("EPISODIC_DB_PATH", str(tmp_path / "e.db"))
    pid = people_store.upsert_person(full_name="Filipa Mota", role="CPO")
    out = json.loads(asyncio.run(people_tools.handle_upsert_person({"full_name": "Filipa Mota", "person_id": pid, "role": "Chief Product Officer"})))
    assert out["action"] == "updated"
