"""In the chat loop: a follow-up a turn on someone's texts sets for that
person alone (``levels.plain_reminder``) reaches its handler, which keeps it
as a plain reminder, instead of waiting on a card; one that isn't still
waits. A round counts the plain reminders before it (``already``)."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import pytest

from openexecutive.orchestrator import levels, outside_mode
from openexecutive.orchestrator.session import Session
from tests.unit.test_executive_tool_error_isolation import (
    _FinalMsg,
    _run_loop,
    _ScriptedProvider,
    _TextBlock,
    _tool_results,
    _ToolUseBlock,
)
from tests.unit.test_unrostered_speaker import db  # noqa: F401  (the roster)


def _run(monkeypatch: pytest.MonkeyPatch, steps: list[dict[str, Any]], *, cap: int = 5) -> tuple[list[str], dict[str, Any]]:
    from openexecutive.orchestrator import outside_content, take_the_lead
    from openexecutive.orchestrator.executive import Executive
    from openexecutive.orchestrator.schedule_tools import current_session

    monkeypatch.setattr(outside_mode, "get_mode", lambda **_: outside_mode.TRUST)
    monkeypatch.setattr(take_the_lead, "executive_on", lambda: False)
    asked: list[tuple[str, int]] = []

    def plain(tool: str, tool_input: Any, *, already: int = 0) -> Any:
        asked.append((str(tool_input.get("title")), already))
        if tool != "schedule_followup" or tool_input.get("assigned_to_person_id") or already >= cap:
            return None
        return 1, str(tool_input.get("title")), datetime.now(UTC)

    monkeypatch.setattr(levels, "plain_reminder", plain)
    ran: list[str] = []

    async def schedule_followup(tool_input: dict[str, Any]) -> str:
        ran.append(str(tool_input.get("title")))
        return json.dumps({"status": "reminder_set"})

    provider = _ScriptedProvider([
        _FinalMsg([_ToolUseBlock(f"tu-{i}", "schedule_followup", step) for i, step in enumerate(steps)],
                  stop_reason="tool_use"),
        _FinalMsg([_TextBlock("done")], stop_reason="end_turn"),
    ])
    session = Session(session_id="texts-turn", unattended=True, sender_off_team=True, answers_a_text=True,
                      caller_person_id=1)
    token = current_session.set(session)
    before = outside_content._TURN.get()
    outside_content.begin_turn(session, user_message="Wright's texted: dumpster comes Friday")
    try:
        with patch.dict("openexecutive.orchestrator.executive._ALL_SKILL_HANDLERS",
                        {"schedule_followup": schedule_followup}):
            _run_loop(provider, Executive(mcp_gateway=None))
    finally:
        outside_content._TURN.set(before)
        current_session.reset(token)
    return ran, {k: json.loads(v) for k, v in _tool_results(provider, 1).items()}


def test_a_reminder_for_the_person_reaches_its_handler(monkeypatch: pytest.MonkeyPatch) -> None:
    ran, results = _run(monkeypatch, [{"run_at": "2030-01-01T09:00", "title": "Call Wright's"}])
    assert ran == ["Call Wright's"] and results["tu-0"]["status"] == "reminder_set"


def test_a_follow_up_for_someone_else_still_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    ran, results = _run(
        monkeypatch, [{"run_at": "2030-01-01T09:00", "title": "Call Wright's", "assigned_to_person_id": 4}],
    )
    assert ran == [] and results["tu-0"]["status"] == "waiting_for_approval"


def test_past_the_rounds_count_the_rest_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    steps = [{"run_at": "2030-01-01T09:00", "title": f"Call {n}"} for n in ("Ann", "Bo", "Cy")]
    ran, results = _run(monkeypatch, steps, cap=2)
    assert ran == ["Call Ann", "Call Bo"]
    assert results["tu-2"]["status"] == "waiting_for_approval"
