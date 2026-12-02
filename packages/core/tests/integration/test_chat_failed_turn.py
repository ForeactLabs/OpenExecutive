"""A chat turn that fails keeps the person's message and says it failed."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from openexecutive.api.routes import chat as chat_route
from openexecutive.memory import episodic, session_store
from openexecutive.memory.company_profile import CompanyProfile


@pytest.fixture(autouse=True)
def _reset_route_state() -> None:
    chat_route._sessions.clear()


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    db_path = Path("./episodic_memory.db").resolve()
    monkeypatch.setattr(episodic, "DB_PATH", db_path)
    monkeypatch.setattr(session_store, "DB_PATH", db_path)
    episodic.initialize_db(db_path)
    return db_path


@pytest.fixture()
def patched_deps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    from openexecutive.knowledge import retriever
    from openexecutive.onboarding import profile_builder
    from openexecutive.utils import session_title

    monkeypatch.setattr(profile_builder, "load_or_create_profile", lambda: CompanyProfile())
    monkeypatch.setattr(retriever, "retrieve", lambda **_k: "")

    async def _no_title(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(session_title, "generate_session_title", _no_title)


def _failing(partial: str) -> type:
    from openexecutive.orchestrator import executive as exec_mod

    class _Failing:
        _THINKING = exec_mod.Executive._THINKING

        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def stream_chat(self, **_kwargs: Any) -> AsyncIterator[str]:
            if partial:
                yield partial
            raise RuntimeError("400 from the model provider")

        async def stream_chat_with_committee(self, **_kwargs: Any) -> AsyncIterator[Any]:
            raise RuntimeError("unused")
            yield ""  # pragma: no cover

    return _Failing


def _events(body: str) -> list[dict[str, Any]]:
    return [json.loads(line[len("data: "):]) for line in body.splitlines() if line.startswith("data: ")]


@pytest.mark.parametrize("partial", ["", "I opened Disney's resort search."])
def test_failed_turn_keeps_message_and_says_it_failed(
    temp_db: Path, patched_deps: None, monkeypatch: pytest.MonkeyPatch, partial: str
) -> None:
    from openexecutive.orchestrator import executive as exec_mod

    monkeypatch.setattr(exec_mod, "Executive", _failing(partial))
    app = FastAPI()
    app.include_router(chat_route.router)

    resp = TestClient(app).post("/chat", json={"message": "Use your browser"})

    assert resp.status_code == 200
    events = _events(resp.text)
    assert not [e for e in events if e.get("type") == "error"]
    done = next(e for e in events if e.get("type") == "done")
    assert done.get("message_id")
    assert any(
        e.get("type") == "chunk" and chat_route.FAILED_TURN_NOTE in e.get("content", "") for e in events
    )
    history = session_store.load_messages(done["session_id"], db_path=temp_db)
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "Use your browser"
    assert history[1]["content"].endswith(chat_route.FAILED_TURN_NOTE)
    assert history[1]["content"].startswith(partial or chat_route.FAILED_TURN_NOTE)


async def test_background_drain_hears_a_failed_turn_as_not_answered() -> None:
    """An approved card's run must not read a failed turn's saved note as done."""

    async def _body() -> AsyncIterator[str]:
        yield 'data: {"type": "chunk", "content": "note"}\n\n'
        yield 'data: {"type": "done", "session_id": "s", "message_id": 3, "failed": true}\n\n'

    heard: list[bool] = []
    await chat_route._drain_background_turn(_body(), "s", heard.append)
    assert heard == [False]


def test_failed_turn_done_frame_is_marked_failed(
    temp_db: Path, patched_deps: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from openexecutive.orchestrator import executive as exec_mod

    monkeypatch.setattr(exec_mod, "Executive", _failing(""))
    app = FastAPI()
    app.include_router(chat_route.router)
    events = _events(TestClient(app).post("/chat", json={"message": "hi"}).text)
    assert next(e for e in events if e.get("type") == "done").get("failed") is True
