"""Long Python jobs keep running while the chat goes on.

A job on the job runner may take up to ``python_job_background_timeout_s``
(a video from a dozen photos takes a few minutes). A web chat turn that ran
it used to wait the whole time, and the person could do nothing else in
that chat. Now the turn waits ``WAIT_IN_TURN_S`` (``wait_or_carry_on``): a
job done by then answers as before; one still running keeps going on its
own, and the tool tells the model so, which tells the person it will post
the result in the chat.

When the job ends, the Executive takes one more turn in that chat
(``_carry_on``), as the person who asked, the way their own turn would: it
reads the chat and the job's result, posts the result (the file links), and
does any next step the chat laid out for it. It is an unattended turn, so
Approvals, Your rules and In training decide every step it takes, and a step
that waits goes on the asker's own list. It holds the chat's turn lock, as a
web turn does, so it never runs beside one. Open pages read the chat again
(``chat_live``), and each listener (``on_posted``) hears of it: an install
can tell the person's phone.

A restart cuts a running job off. Each one is kept in ``python_jobs_running``
while it runs, and ``recover`` posts a line in its chat at the next start
saying so, so nobody waits for a result that will never come.
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import logging
import sqlite3
import time
import uuid
from collections.abc import Awaitable, Callable, Coroutine, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# How long a chat turn waits on a job before it carries on without it.
WAIT_IN_TURN_S = 60.0
# What open pages hear when the result is posted: they read the chat again.
POSTED_EVENT = {"type": "turn_ended", "turn_key": "python_job"}
CUT_OFF_REPLY = (
    "The job making {label} here was cut off when I restarted, so its result never came. "
    "Ask me again and I'll run it again."
)
_LABEL_CHARS = 60

_SCHEMA = """
CREATE TABLE IF NOT EXISTS python_jobs_running (
    job_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    person_id INTEGER,
    label TEXT NOT NULL,
    started_at TEXT NOT NULL
)
"""


@dataclass(frozen=True)
class Posted:
    """A long job's result, posted in its chat."""

    session_id: str
    person_id: int | None
    label: str
    text: str
    ok: bool


_listeners: list[Callable[[Posted], Awaitable[None]]] = []
# Jobs still running and their carry-on turns, kept so a task isn't dropped.
_tasks: set[asyncio.Task[Any]] = set()


def on_posted(listener: Callable[[Posted], Awaitable[None]]) -> None:
    """Call ``listener`` each time a long job's result is posted in its chat."""
    _listeners.append(listener)


def can_carry_on() -> bool:
    """Whether this turn may leave a long job running and carry on: a web
    chat turn someone is in, with a job runner to run it on."""
    from openexecutive.config import get_settings
    from openexecutive.orchestrator.schedule_tools import current_session

    session = current_session.get(None)
    return bool(
        get_settings().python_job_runner_url
        and session is not None
        and getattr(session, "from_web_chat", False)
        and not getattr(session, "unattended", False)
        and getattr(session, "session_id", "")
    )


def label_of(value: Any) -> str:
    """The few words naming what a job makes ("promo video")."""
    text = " ".join(str(value or "").split())[:_LABEL_CHARS]
    return text or "your file"


async def wait_or_carry_on(work: Coroutine[Any, Any, str], *, label: str) -> str:
    """``work``'s reply when it ends within ``WAIT_IN_TURN_S``; else it keeps
    running and the reply says so, and its result is posted in the chat
    when it ends. Stopping the turn while it waits stops the job."""
    from openexecutive.orchestrator.schedule_tools import current_session

    task: asyncio.Task[str] = asyncio.create_task(work)
    try:
        done, _ = await asyncio.wait({task}, timeout=WAIT_IN_TURN_S)
    except asyncio.CancelledError:
        task.cancel()
        raise
    if task in done:
        return task.result()
    session = current_session.get()
    job = _Job(
        job_id=uuid.uuid4().hex, session_id=str(session.session_id),
        person_id=getattr(session, "caller_person_id", None), label=label, started=time.monotonic(),
    )
    await asyncio.to_thread(_record, job)
    _tasks.add(task)
    task.add_done_callback(lambda t: _start(_after(t, job, session)))
    return json.dumps({
        "running": True,
        "label": label,
        "note": (
            "The job is still running and will keep going on its own (it can take several minutes). "
            "Tell the person in a sentence that it's under way and you'll post the result in this chat when "
            "it's done, and that they can keep chatting meanwhile. Don't run it again or wait for it."
        ),
    })


@dataclass(frozen=True)
class _Job:
    job_id: str
    session_id: str
    person_id: int | None
    label: str
    started: float


def _start(coro: Coroutine[Any, Any, None]) -> None:
    task = asyncio.get_running_loop().create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _after(task: asyncio.Task[str], job: _Job, session: Any) -> None:
    """Post the job's result in its chat and tell the listeners. Never raises."""
    _tasks.discard(task)
    try:
        if task.cancelled():
            reply = json.dumps({"error": "the job was stopped before it finished"})
        elif task.exception() is not None:
            logger.error("python job: a long job failed", exc_info=task.exception())
            reply = json.dumps({"error": "the job failed on the server before it could finish"})
        else:
            reply = task.result()
        text = await _carry_on(job, session, reply)
    except Exception:
        logger.exception("python job: couldn't post a long job's result in %s", job.session_id)
        text = ""
    finally:
        await asyncio.to_thread(_forget, job.job_id)
    if not text:
        return
    posted = Posted(
        session_id=job.session_id, person_id=job.person_id, label=job.label, text=text,
        ok=_ok(reply),
    )
    for listener in list(_listeners):
        try:
            await listener(posted)
        except Exception:
            logger.exception("python job: a listener failed on a posted result")


def _ok(reply: str) -> bool:
    try:
        body = json.loads(reply)
    except ValueError:
        return False
    return isinstance(body, dict) and "error" not in body and "files_error" not in body


def _prompt(job: _Job, reply: str, minutes: int) -> str:
    return (
        "[PYTHON JOB FINISHED]\n"
        f"The Python job you started in this chat ({job.label}) has finished after about {minutes} "
        "minute(s), while the person went on with other things. Its result, as run_python_job returns it:\n"
        f"{reply}\n\n"
        "Write the reply that posts it in this chat now: what came out, in a sentence or two, with each "
        "file's `show` line exactly as it is. If it failed, say so plainly and what you'd try instead. "
        "Then, if this chat set out a next step that was waiting on this job, do it now as you would on "
        "the person's own turn, and say what you did. Don't ask them anything you can do yourself."
    )


async def _carry_on(job: _Job, session: Any, reply: str) -> str:
    """One unattended turn in the job's chat, as the person who asked: what
    it posted, or "" when the chat is gone or nothing was posted."""
    from openexecutive.api.routes.chat import _acquire_session_turn, _release_session_turn
    from openexecutive.config import get_settings

    settings = get_settings()
    lock = await _acquire_session_turn(
        job.session_id, settings.chat_stream_timeout_s + settings.committee_extra_timeout_s
    )
    try:
        return await _post(job, session, reply)
    finally:
        _release_session_turn(job.session_id, lock)


async def _post(job: _Job, session: Any, reply: str) -> str:
    from openexecutive.api import chat_live
    from openexecutive.memory import episodic
    from openexecutive.memory.session_store import (
        get_session_metadata,
        load_messages,
        save_message,
        update_session_timestamp,
    )
    from openexecutive.orchestrator.executive import REFUSED_REPLY, Executive
    from openexecutive.orchestrator.mcp_gateway import ensure_active_gateway
    from openexecutive.orchestrator.schedule_tools import current_session

    path = episodic.DB_PATH
    if await asyncio.to_thread(get_session_metadata, job.session_id, path) is None:
        return ""  # the chat was deleted while the job ran
    history = await asyncio.to_thread(load_messages, job.session_id, path)
    # The asking turn's session, as that person in that chat, but nobody is
    # there to answer inline now: what waits goes on their list.
    carried = dataclasses.replace(
        session, conversation_history=history, unattended=True, notes_text="", notes_context="",
        turn_ask="", steps_held=0, answering_card=None, replay=False, replay_calls=[],
    )
    minutes = max(1, round((time.monotonic() - job.started) / 60))
    answer = ""
    token = current_session.set(carried)
    try:
        answer = (await Executive(mcp_gateway=await ensure_active_gateway()).chat(
            user_message=_prompt(job, reply, minutes),
            session=carried,
            person_id=job.person_id,
            # Nothing of this turn is the person's own words.
            memory_text="",
        )).strip()
    except Exception:
        logger.exception("python job: the turn after a long job failed in %s", job.session_id)
    finally:
        current_session.reset(token)
    if not answer or answer == REFUSED_REPLY:
        answer = _plain(job, reply)
    await asyncio.to_thread(save_message, job.session_id, "assistant", answer, path)
    await asyncio.to_thread(update_session_timestamp, job.session_id, path)
    with contextlib.suppress(Exception):
        chat_live.publish(job.session_id, POSTED_EVENT)
    return answer


def _plain(job: _Job, reply: str) -> str:
    """The result in plain words when the turn couldn't write it."""
    try:
        body = json.loads(reply)
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    if body.get("error") or body.get("files_error"):
        return f"Making {job.label} didn't work: {str(body.get('error') or body.get('files_error'))[:500]}"
    lines = [f"Your {job.label} is ready."]
    lines += [str(f.get("show")) for f in body.get("files") or [] if isinstance(f, dict) and f.get("show")]
    return "\n\n".join(lines)


# -- Jobs cut off by a restart ------------------------------------------------ #


@contextlib.contextmanager
def _conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    from openexecutive.memory import episodic

    with episodic._get_conn(db_path or episodic.DB_PATH) as conn:
        conn.execute(_SCHEMA)
        yield conn


def _record(job: _Job) -> None:
    try:
        with _conn() as conn:
            conn.execute(
                "INSERT INTO python_jobs_running (job_id, session_id, person_id, label, started_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (job.job_id, job.session_id, job.person_id, job.label, datetime.now(UTC).isoformat()),
            )
    except Exception:
        logger.warning("python job: couldn't note a long job", exc_info=True)


def _forget(job_id: str) -> None:
    try:
        with _conn() as conn:
            conn.execute("DELETE FROM python_jobs_running WHERE job_id = ?", (job_id,))
    except Exception:
        logger.warning("python job: couldn't clear a long job", exc_info=True)


def running(session_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    """The long jobs running in a chat: label and when each started."""
    try:
        with _conn(db_path) as conn:
            rows = conn.execute(
                "SELECT label, started_at FROM python_jobs_running WHERE session_id = ? ORDER BY started_at",
                (session_id,),
            ).fetchall()
    except Exception:
        logger.warning("python job: couldn't read running jobs", exc_info=True)
        return []
    return [{"label": label, "started_at": started} for label, started in rows]


def recover(db_path: Path | None = None) -> int:
    """At start: every long job still listed was cut off by the restart. Say
    so in its chat (if the chat is still there) and clear it. Returns how
    many. Never raises."""
    from openexecutive.memory import episodic
    from openexecutive.memory.session_store import get_session_metadata, save_message

    path = db_path or episodic.DB_PATH
    try:
        with _conn(path) as conn:
            rows = conn.execute("SELECT job_id, session_id, label FROM python_jobs_running").fetchall()
            conn.execute("DELETE FROM python_jobs_running")
    except Exception:
        logger.warning("python job: couldn't read cut-off jobs", exc_info=True)
        return 0
    told = 0
    for _, session_id, label in rows:
        try:
            if get_session_metadata(session_id, db_path=path) is not None:
                save_message(session_id, "assistant", CUT_OFF_REPLY.format(label=label), db_path=path)
                told += 1
        except Exception:
            logger.warning("python job: couldn't tell a chat its job was cut off", exc_info=True)
    return told
