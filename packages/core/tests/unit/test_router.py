"""Unit tests for the specialist router.

Verifies route_to_specialist and route_parallel forward what each specialist
reads to BaseAgent.analyze. The agents in SPECIALIST_REGISTRY are patched so no
real API call is made.
"""
from __future__ import annotations

import asyncio
import os
from unittest.mock import AsyncMock, patch

import pytest

os.environ.setdefault("ANTHROPIC_API_KEY", "sk-test-not-used")

from openexecutive.orchestrator.router import (  # noqa: E402
    SPECIALIST_REGISTRY,
    route_parallel,
    route_to_specialist,
)


def test_route_to_specialist_passes_its_context_to_analyze(monkeypatch) -> None:
    monkeypatch.setattr(
        "openexecutive.orchestrator.router.load_company_stage", lambda: ""
    )
    monkeypatch.setattr(
        "openexecutive.orchestrator.router.load_principal_role", lambda: ""
    )
    monkeypatch.setattr(
        "openexecutive.memory.facts.render_facts_for_prompt", lambda **kw: "STANDING FACTS — x"
    )
    analyze_mock = AsyncMock(return_value="analysis result")
    with patch.object(SPECIALIST_REGISTRY["cso"], "analyze", analyze_mock):
        result = asyncio.run(
            route_to_specialist(
                specialist_name="cso",
                query="strategic question",
                context="ctx",
                retrieved_knowledge="rag",
            )
        )
    assert result == "analysis result"
    analyze_mock.assert_awaited_once_with(
        query="strategic question",
        context="ctx",
        retrieved_knowledge="rag",
        failure_cases="",
        department_memory="",
        company_stage="",
        principal_role="",
        standing_facts="STANDING FACTS — x",
        actor="specialist_workflow",
    )


def test_route_parallel_tags_chat_consults_with_the_specialist_actor() -> None:
    cso_mock = AsyncMock(return_value="x")
    with patch.object(SPECIALIST_REGISTRY["cso"], "analyze", cso_mock):
        asyncio.run(
            route_parallel(
                [{"specialist": "cso", "query": "q"}],
                retrieved_knowledge_map={"cso": ""},
            )
        )
    assert cso_mock.await_args.kwargs["actor"] == "specialist"


def test_specialists_get_no_past_decisions_block() -> None:
    analyze_mock = AsyncMock(return_value="x")
    with patch.object(SPECIALIST_REGISTRY["cfo"], "analyze", analyze_mock):
        asyncio.run(route_to_specialist(specialist_name="cfo", query="q"))
    assert "episodic_context" not in analyze_mock.await_args.kwargs


def test_route_parallel_runs_each_specialist_with_its_own_call() -> None:
    """Every specialist in the batch runs with its own query and context.

    Passing an empty retrieved_knowledge_map={} short-circuits the per-call
    auto-RAG (which would otherwise call into ChromaDB).
    """
    cso_mock = AsyncMock(return_value="cso-out")
    cfo_mock = AsyncMock(return_value="cfo-out")
    with (
        patch.object(SPECIALIST_REGISTRY["cso"], "analyze", cso_mock),
        patch.object(SPECIALIST_REGISTRY["cfo"], "analyze", cfo_mock),
    ):
        results = asyncio.run(
            route_parallel(
                calls=[
                    {"specialist": "cso", "query": "strategy q", "context": "c1"},
                    {"specialist": "cfo", "query": "finance q", "context": "c2"},
                ],
                retrieved_knowledge_map={},
            )
        )
    assert results == ["cso-out", "cfo-out"]
    assert cso_mock.await_args.kwargs["context"] == "c1"
    assert cfo_mock.await_args.kwargs["context"] == "c2"


def test_route_parallel_preserves_per_specialist_retrieved_knowledge() -> None:
    """retrieved_knowledge_map is per-specialist."""
    cso_mock = AsyncMock(return_value="x")
    cfo_mock = AsyncMock(return_value="y")
    with (
        patch.object(SPECIALIST_REGISTRY["cso"], "analyze", cso_mock),
        patch.object(SPECIALIST_REGISTRY["cfo"], "analyze", cfo_mock),
    ):
        asyncio.run(
            route_parallel(
                calls=[
                    {"specialist": "cso", "query": "q1"},
                    {"specialist": "cfo", "query": "q2"},
                ],
                retrieved_knowledge_map={"cso": "STRAT_RAG", "cfo": "FIN_RAG"},
            )
        )
    assert cso_mock.await_args.kwargs["retrieved_knowledge"] == "STRAT_RAG"
    assert cfo_mock.await_args.kwargs["retrieved_knowledge"] == "FIN_RAG"


def test_route_to_specialist_unknown_returns_error_string() -> None:
    """Pre-existing behaviour — guard against regression."""
    result = asyncio.run(route_to_specialist(specialist_name="nope", query="x"))
    assert "Unknown specialist" in result


def test_every_specialist_has_a_short_option() -> None:
    from openexecutive.orchestrator.router import SPECIALIST_REGISTRY, SPECIALIST_SHORT

    assert set(SPECIALIST_SHORT) == set(SPECIALIST_REGISTRY)


@pytest.mark.parametrize(
    ("key", "cue"),
    [("sales", "discounting"), ("cmo", "crisis"), ("cso", "OKRs"), ("cfo", "fundraising")],
)
def test_the_specialist_options_keep_their_routing_cues(key: str, cue: str) -> None:
    from openexecutive.orchestrator.router import SPECIALIST_TOOLS

    text = SPECIALIST_TOOLS[0]["input_schema"]["properties"]["specialist"]["description"]
    text = text.partition(": ")[2]
    option = next(part for part in text.split("; ") if part.startswith(f"{key} ("))
    assert cue in option
