"""A judge reply with no score in it leaves the answer ungraded, not graded 0.

A 0 is below the scale's worst mark. It went into the ablation's averages as
if the judge had given it, so one cut-off reply could turn "no difference"
into "the knowledge base helped by 4 points".
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from openexecutive.agents import triage as triage_module
from openexecutive.evals import ablation, judges
from openexecutive.evals import runner as runner_module

GOOD = '{"overall": 4, "notes": "ok"}'
UNREADABLE = {
    "empty": "",
    "prose": "I would give this answer a four.",
    "cut off": '{"persona_coherence": 4, "domain_accuracy": 4, "act',
    "no overall": '{"persona_coherence": 4, "notes": "ok"}',
    "overall is null": '{"overall": null, "notes": "ok"}',
    "overall is a word": '{"overall": "good"}',
    "below the scale": '{"overall": 0}',
    "above the scale": '{"overall": 40}',
    "not a number": '{"overall": NaN}',
}


@pytest.mark.parametrize("reply", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_reply_without_a_score_is_an_error(reply: str) -> None:
    with pytest.raises(judges.JudgeReplyError, match="no overall score from 1 to 5"):
        judges.read_verdict(reply)


def test_the_error_shows_what_the_judge_wrote() -> None:
    with pytest.raises(judges.JudgeReplyError, match="give this answer a four"):
        judges.read_verdict(UNREADABLE["prose"])


@pytest.mark.parametrize(
    ("reply", "overall"),
    [
        (GOOD, 4.0),
        ('{"overall": 1}', 1.0),
        ('{"overall": 5}', 5.0),
        ('{"overall": "3.5"}', 3.5),
        ('```json\n{"overall": 4, "notes": "ok"}\n```', 4.0),
    ],
)
def test_a_reply_with_a_score_is_read(reply: str, overall: float) -> None:
    assert judges.read_verdict(reply)["overall"] == overall


def test_the_other_scores_and_the_notes_are_kept() -> None:
    assert judges.read_verdict('{"actionability": 3, "overall": 4, "notes": "ok"}') == {
        "actionability": 3,
        "overall": 4,
        "notes": "ok",
    }


def _script(name: str, *path: str) -> ModuleType:
    script = Path(__file__).resolve().parents[4].joinpath("evals", *path)
    spec = importlib.util.spec_from_file_location(name, script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _judges(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(sys, "path", list(sys.path))
    script = _script("run_evals_judges_under_test", "run_evals.py")
    triage = _script("triage_judge_under_test", "judges", "triage_judge.py")
    workflow = {"workflow": "w", "description": "d"}
    return {
        "chat": lambda: judges.judge_chat({"query": "q"}, "r"),
        "workflow": lambda: judges.judge_workflow(workflow, "a"),
        "inbox": lambda: judges.judge_inbox({}, {}),
        "triage": lambda: judges.judge_triage({}, {}),
        "script chat": lambda: script.judge_response({"query": "q"}, "r"),
        "script workflow": lambda: script.judge_workflow(workflow, "a"),
        "script triage": lambda: triage.judge_triage({}, {}),
    }


@pytest.mark.parametrize(
    "judge", ["chat", "workflow", "inbox", "triage", "script chat", "script workflow", "script triage"]
)
def test_every_judge_refuses_an_unreadable_reply(monkeypatch: pytest.MonkeyPatch, judge: str) -> None:
    replies = [GOOD, UNREADABLE["cut off"]]

    async def reply(*_a: Any, **_k: Any) -> str:
        return replies.pop(0)

    monkeypatch.setattr(judges, "judge_message", reply)
    call = _judges(monkeypatch)[judge]

    assert asyncio.run(call())["overall"] == 4
    with pytest.raises(judges.JudgeReplyError):
        asyncio.run(call())


SCENARIOS = [
    {"id": name, "domain": "finance", "event": {"source": "email", "external_id": name, "subject": name}}
    for name in ("read", "unread")
]


@pytest.fixture
def suite(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Two triage scenarios; the judge's replies for "unread", one per run."""
    unread: list[str] = []

    class _Decision:
        def model_dump(self, **_k: Any) -> dict[str, Any]:
            return {"alert": True}

    class _Agent:
        async def triage(self, *_a: Any, **_k: Any) -> _Decision:
            return _Decision()

    async def reply(prompt: str, **_k: Any) -> str:
        return unread.pop(0) if "subject: unread" in prompt else GOOD

    monkeypatch.setattr(triage_module, "TriageAgent", _Agent)
    monkeypatch.setattr(judges, "judge_message", reply)
    monkeypatch.setattr(runner_module, "load_scenarios", lambda **_k: SCENARIOS)
    monkeypatch.setattr("openexecutive.evals.scenarios.load_scenarios", lambda **_k: SCENARIOS)
    return unread


def test_the_run_reports_it_as_an_error_and_not_as_a_score(suite: list[str]) -> None:
    suite.append(UNREADABLE["cut off"])

    async def run() -> list[dict[str, Any]]:
        return [ev async for ev in runner_module.run_scenarios(kind="triage")]

    events = asyncio.run(run())

    assert [ev["scenario_id"] for ev in events if ev["type"] == "scenario_done"] == ["read"]
    [error] = [ev for ev in events if ev["type"] == "scenario_error"]
    assert error["scenario_id"] == "unread"
    assert "no overall score" in error["error"]
    assert (events[-1]["type"], events[-1]["passed"], events[-1]["total"]) == ("suite_done", 1, 2)


@pytest.mark.parametrize(
    "replies", [[GOOD, UNREADABLE["cut off"]], [UNREADABLE["cut off"], GOOD]], ids=["off arm", "on arm"]
)
def test_the_ablation_leaves_it_out_of_the_average(suite: list[str], replies: list[str]) -> None:
    """Every answer that was graded got a 4, so retrieval made no difference."""
    suite.extend(replies)

    report = asyncio.run(ablation.run_ablation(kind="triage"))

    assert report["overall_avg_on_minus_off"] == 0
    assert (report["n_compared"], report["skipped_ids"]) == (1, ["unread"])


def test_the_script_writes_it_down_as_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``evals/run_evals.py`` prints ERROR, and its results file has no score for it."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    script = _script("run_evals_main_under_test", "run_evals.py")
    for name in ("openexecutive.memory.episodic.initialize_db", "openexecutive.agents.overrides.initialize_overrides_db"):
        monkeypatch.setattr(name, lambda: None)
    monkeypatch.setattr("openexecutive.knowledge.review_store.ReviewStore.initialize_db", lambda: None)
    monkeypatch.setenv("COMPANY_PROFILE_PATH", str(tmp_path / "profile.yaml"))
    monkeypatch.setenv("VECTOR_STORE_PATH", str(tmp_path / "chroma"))

    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    for name in ("read", "unread"):
        (scenarios / f"{name}.yaml").write_text(json.dumps({"id": name, "description": name, "domain": "finance", "query": "q"}))
    args = ["run_evals.py", "--scenarios", str(scenarios), "--output", str(tmp_path / "out")]
    monkeypatch.setattr(sys, "argv", args)

    async def answer(scenario: dict[str, Any], *_a: Any) -> dict[str, Any]:
        return {"id": scenario["id"], "response": scenario["id"]}

    async def reply(prompt: str, **_k: Any) -> str:
        return UNREADABLE["cut off"] if "RESPONSE: unread" in prompt else GOOD

    monkeypatch.setattr("openexecutive.orchestrator.executive.Executive", lambda **_k: None)
    monkeypatch.setattr(script, "run_eval", answer)
    monkeypatch.setattr(judges, "judge_message", reply)

    with pytest.raises(SystemExit):  # one of two passed, under the script's 80%
        asyncio.run(script.main())

    out = capsys.readouterr().out
    assert "ERROR: the judge's reply had no overall score" in out
    assert "Results: 1/2 passed" in out
    [results] = [json.loads(f.read_text()) for f in (tmp_path / "out").glob("eval_results_*.json")]
    assert [(r["id"], "scores" in r, r["passed"]) for r in results] == [("read", True, True), ("unread", False, False)]
