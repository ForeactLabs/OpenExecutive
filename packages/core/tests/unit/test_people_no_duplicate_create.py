"""upsert_person must not create a second active row with the same name."""
import asyncio
import json

import pytest

from openexecutive.memory import episodic
from openexecutive.orchestrator import people_tools
from openexecutive.orchestrator.schedule_tools import current_session
from openexecutive.orchestrator.session import Session
from openexecutive.people import registry as people_registry
from openexecutive.people import store as people_store


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    path = tmp_path / "people.db"
    monkeypatch.setattr(people_store, "DB_PATH", path)
    monkeypatch.setattr(episodic, "DB_PATH", path)
    episodic.initialize_db(path)
    people_store.initialize_db()
    owner = people_store.upsert_person(full_name="The Owner", is_principal=True)
    people_registry.invalidate()
    token = current_session.set(Session(from_web_chat=True, caller_person_id=owner))
    yield
    current_session.reset(token)
    people_registry.invalidate()


def test_create_with_existing_name_is_rejected():
    pid = people_store.upsert_person(full_name="Filipa Mota", role="CPO")
    out = json.loads(asyncio.run(people_tools.handle_upsert_person({"full_name": " filipa mota "})))
    assert "already exists" in out["error"] and str(pid) in out["error"]
    assert len(people_store.list_people()) == 2  # owner + Filipa


def test_update_by_person_id_still_works():
    pid = people_store.upsert_person(full_name="Filipa Mota", role="CPO")
    out = json.loads(asyncio.run(people_tools.handle_upsert_person({"full_name": "Filipa Mota", "person_id": pid, "role": "Chief Product Officer"})))
    assert out["action"] == "updated"


def test_create_with_existing_contact_name_is_rejected():
    pid = people_store.upsert_person(full_name="Ana Silva", role="Client", kind="contact")
    out = json.loads(asyncio.run(people_tools.handle_upsert_person({"full_name": "Ana Silva"})))
    assert "already exists" in out["error"] and str(pid) in out["error"]


@pytest.mark.parametrize(
    "new_email, allowed",
    [("other@b.example", True), ("Ana@A.example", False), (None, False)],
)
def test_same_name_needs_a_different_email(new_email, allowed):
    people_store.upsert_person(full_name="Ana Silva", email="ana@a.example")
    args = {"full_name": "Ana Silva"} | ({"email": new_email} if new_email else {})
    out = json.loads(asyncio.run(people_tools.handle_upsert_person(args)))
    assert ("error" not in out) is allowed
