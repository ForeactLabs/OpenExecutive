"""Every one of our own steps that can wait on a card has card words.

A card's title comes from ``take_the_lead.summarize`` and its lines from
``card_details.plain``. A step with no words of its own falls back to its
raw name ("Send department message") and its raw field names ("Integration:
google_chat"), which is how cards drifted before. This reads every tool
definition in the code, so a new step or a new field fails here until it
has card words, or is listed as one that never waits
(``card_details.NO_CARD_TOOLS``).
"""
from __future__ import annotations

import importlib
import pkgutil
from typing import Any

import pytest

import openexecutive
from openexecutive.orchestrator import card_details, take_the_lead

# Modules that only run as a command or hold test scenarios.
_SKIP = (".evals", ".__main__", ".cli")


def _definitions() -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for info in pkgutil.walk_packages(openexecutive.__path__, "openexecutive."):
        if any(part in info.name for part in _SKIP):
            continue
        try:
            module = importlib.import_module(info.name)
        except Exception:
            continue
        for value in vars(module).values():
            if isinstance(value, dict) and "input_schema" not in value:
                items: Any = list(value.values())
            elif isinstance(value, (list, tuple)):
                items = value
            else:
                items = [value]
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("input_schema"), dict):
                    name = item.get("name")
                    if isinstance(name, str):
                        found.setdefault(name, item)
    # The browser's steps are keyed by name rather than carrying one.
    from openexecutive.browser.tools import TOOLS as BROWSER

    for name, item in BROWSER.items():
        found.setdefault(name, {**item, "name": name})
    return found


_ALL = _definitions()
_CARDED = sorted(n for n in _ALL if n not in card_details.NO_CARD_TOOLS)


def test_reads_the_tool_definitions():
    # Enough of the code was read for the checks below to mean something.
    assert len(_ALL) > 100
    for name in ("send_department_message", "schedule_followup", "draft_artifact", "browser_click_at"):
        assert name in _CARDED


def test_no_card_list_names_real_tools():
    assert sorted(card_details.NO_CARD_TOOLS - set(_ALL)) == []


@pytest.mark.parametrize("tool", _CARDED)
def test_title_is_not_the_raw_name(tool):
    raw = tool.replace("_", " ").strip().capitalize()
    assert take_the_lead.summarize(tool, {}, quote=False) != raw, f"{tool} needs a plain title (STEP_WORDS)"


@pytest.mark.parametrize("tool", _CARDED)
def test_every_field_has_card_words(tool):
    props = (_ALL[tool].get("input_schema") or {}).get("properties") or {}
    missing = []
    for key in props:
        known, _ = card_details.own_field(tool, key)
        # People, departments and goals by number are named by _own_ref.
        if known or card_details._own_ref(tool, key.lower(), 12) is not None or key.lower().endswith("person_id"):
            continue
        if key.lower() in ("run_at", "start", "end", "start_time", "end_time"):
            continue
        missing.append(key)
    assert missing == [], f"{tool}: add a label (or None) for {missing} in card_details.OWN_FIELDS"


def test_field_words_name_real_fields():
    # A label for a field the step doesn't have would hide a rename.
    stale = {
        tool: sorted(set(fields) - set((_ALL[tool].get("input_schema") or {}).get("properties") or {}))
        for tool, fields in card_details.OWN_FIELDS.items()
        if tool in _ALL
    }
    assert {t: f for t, f in stale.items() if f} == {}
    assert sorted(set(card_details.OWN_FIELDS) - set(_ALL)) == []


def test_a_post_to_a_room_can_be_edited_on_its_card():
    step = {"department_slug": "marketing", "integration": "slack", "text": "Launch is Monday."}
    assert [f["field"] for f in take_the_lead.editable_fields("send_department_message", step)] == ["text"]


@pytest.mark.parametrize("text, people", [
    ("which day of the week to start promoting Open Executive after Thanksgiving", False),
    ("a promotion for the launch weekend", False),
    ("we should promote Dana to team lead", True),
    ("she was promoted to manager last week", True),
    ("he is up for promotion", True),
    ("Approve Dana's promotion", True),
    ("Promote Dana", True),
    ("Dana got promoted", True),
    ("We promoted Dana to Engineering Manager", True),
    ("Promote Dana to CTO", True),
    ("promote Leo to engineering manager", True),
    ("Dana's promotion is approved", True),
    ("We are promoting Sam effective Monday", True),
    ("promote the new app on LinkedIn", False),
    ("Promote Dana to VP of Sales", True),
    ("promote Leo to head of marketing", True),
    ("Dana gets a promotion to Product lead", True),
    ("We will promote Sarah after the holidays", True),
    ("Promote Dana effective after Christmas", True),
    ("Promote Leo once the product ships", True),
    ("Dana gets a promotion with the new sales team", True),
    ("Promote Priya, announce it in the newsletter", True),
    ("promoting our launch next week", False),
    ("Promote our sales lead Dana to VP", True),
    ("promote the product manager to director", True),
    ("Promoting the store manager, Leo, to regional lead", True),
    ("promote the events coordinator to head of events", True),
    ("promotion for the sales team", True),
    ("Start promoting Dana to senior engineer", True),
    ("the offer letter is ready", True),
])
def test_promoting_a_product_is_not_a_people_decision(text, people):
    assert bool(take_the_lead._PEOPLE_RE.search(text)) is people


def _dept(slug, title, **rooms):
    from types import SimpleNamespace

    head = rooms.pop("head", None)
    room = {"slack_channel_id": None, "discord_channel_id": None, "telegram_chat_id": None, "google_chat_space": None}
    config = SimpleNamespace(slug=slug, title=title, head_person_id=head, **{**room, **rooms})
    return SimpleNamespace(config=config)


def test_a_post_with_nowhere_to_land_goes_back_instead_of_onto_a_card(monkeypatch):
    depts = {"marketing": _dept("marketing", "Marketing", head=4), "support": _dept("support", "Support", slack_channel_id="C1")}
    monkeypatch.setattr("openexecutive.departments.store.get_department", lambda slug, db_path=None: depts.get(slug))
    monkeypatch.setattr("openexecutive.departments.store.list_departments", lambda db_path=None: list(depts.values()))
    post = {"integration": "google_chat", "text": "Check the releases page."}
    # No such department: it names the ones there are.
    gone = take_the_lead.nowhere_to_go("send_department_message", {**post, "department_slug": "engineering"})
    assert "no 'engineering' department" in gone and "marketing, support" in gone
    # A department with no room in that app: who runs it is reached instead.
    no_room = take_the_lead.nowhere_to_go("send_department_message", {**post, "department_slug": "marketing"})
    assert "no Google Chat room" in no_room and "person_id 4" in no_room
    # A room there: it goes on as before.
    assert take_the_lead.nowhere_to_go(
        "send_department_message", {"integration": "slack", "text": "Hi", "department_slug": "support"},
    ) == ""
    assert take_the_lead.nowhere_to_go("message_person", {"person_id": 4, "text": "Hi"}) == ""
    # Nor does anyone's rule make it wait: there's nothing to approve.
    assert take_the_lead.asked_wait("send_department_message", {**post, "department_slug": "engineering"}, mcp=False) is None


def test_a_step_defined_elsewhere_can_add_its_card_words(monkeypatch):
    from openexecutive.orchestrator import outside_content

    monkeypatch.setattr(outside_content, "STEP_WORDS", dict(outside_content.STEP_WORDS))
    monkeypatch.setattr(card_details, "OWN_FIELDS", {k: dict(v) for k, v in card_details.OWN_FIELDS.items()})
    monkeypatch.setattr(card_details, "NO_CARD_TOOLS", set(card_details.NO_CARD_TOOLS))
    monkeypatch.setattr(card_details, "_OWN_FORMATS", {})
    card_details.card_words(
        "ring_the_bell", title="Ring the bell", fields={"Loud": "How loud", "token": None},
        formats={"loud": lambda v: str(v).upper()},
    )
    assert take_the_lead.summarize("ring_the_bell", {}, quote=False) == "Ring the bell"
    assert card_details.own_field("ring_the_bell", "loud") == (True, "How loud")
    assert card_details.plain("ring_the_bell", {"loud": "very", "token": "x"}) == [{"field": "How loud", "value": "VERY"}]
    card_details.no_card("count_the_bells")
    assert "count_the_bells" in card_details.NO_CARD_TOOLS


@pytest.mark.parametrize("who, group, title", [
    ("Dana, Leo and Sam", True, "Text the group Dana, Leo and Sam"),
    ("Ana, Ben, Cy, Dee, Eve, Fay and Gus", True, "Text the group Ana, Ben, Cy, Dee, Eve…"),
    ("Ruiz, Dana", False, "Text Ruiz, Dana"),
    ("Acme, Inc., Support", False, "Text Acme, Inc., Support"),
])
def test_a_group_text_is_titled_without_guessing_a_count(monkeypatch, who, group, title):
    from types import SimpleNamespace

    from openexecutive.orchestrator import text_tools

    monkeypatch.setattr(text_tools, "recipient_words", lambda tool_input: who)
    monkeypatch.setattr(text_tools, "own_conversation", lambda cid: SimpleNamespace(is_group=group, who=who))
    step = {"conversation_id": "c1", "text": "Running late"}
    assert take_the_lead.summarize("send_text", step, quote=False) == title
