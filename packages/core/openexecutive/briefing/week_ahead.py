"""The week-ahead block of the Monday brief on weekly summaries.

An owner on weekly summaries (``briefing.summary_rhythm``) gets no daily
brief, so Monday's brief covers the whole week: the meetings on their
calendar day by day and what they owe that is due this week. This module
reads the week's calendar and renders that block; the morning brief adds it
to the context the model reads, in the user turn (never a cached system
block), with the line that tells the model this brief covers the week.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

logger = logging.getLogger(__name__)

DAYS = 7
# The most meetings listed for one day, and for the week.
_PER_DAY_MAX = 6
_WEEK_MAX = 30

INSTRUCTION = (
    "THIS IS THE WEEK-AHEAD BRIEF. The reader chose weekly summaries: this is "
    "the only brief they get until Friday's wrap-up. Cover the whole week "
    "below, not only today: the meetings that matter (with what they need to "
    "bring), the deadlines and what they owe this week, follow-ups due, and "
    "the decisions waiting on them. Open with the first thing to do."
)


async def read_week_calendar(now: datetime, tz: tzinfo) -> list[Any] | None:
    """The principal's events from the start of today for ``DAYS`` days, or
    None when there is no calendar to read. Never raises."""
    from openexecutive.briefing.top_three import read_todays_calendar

    try:
        return await read_todays_calendar(now, tz, days=DAYS)
    except Exception:
        logger.exception("week_ahead: calendar read failed")
        return None


def _day_label(day: date, today: date) -> str:
    if day == today:
        return f"{day:%A} (today)"
    return f"{day:%A} {day.day} {day:%B}"


def _event_line(event: Any, tz: tzinfo) -> str:
    title = " ".join(str(event.title or "(untitled)").split())[:80]
    start = event.start.astimezone(tz)
    when = f"{start:%H:%M}"
    if event.end is not None and event.end > event.start:
        when += f"–{event.end.astimezone(tz):%H:%M}"
    return f"- {when} {title}"


def render(
    events: list[Any] | None,
    due_soon: list[dict[str, Any]],
    *,
    now: datetime,
    tz: tzinfo,
    with_due: bool,
    read_cap: int | None = None,
) -> str:
    """The block: the instruction, the week's calendar by day (or a line
    that none could be read), and, with ``with_due``, what is due this week
    (a solo context lists that already). ``read_cap`` is the most events
    one calendar read keeps: a read that filled it may have stopped early."""
    from openexecutive.briefing.top_three import week_read_cap

    read_cap = week_read_cap() if read_cap is None else read_cap
    today = now.astimezone(tz).date()
    lines = [INSTRUCTION, "", "THE WEEK AHEAD"]
    if events is None:
        lines.append("Calendar: not connected, so no meetings are listed.")
    else:
        timed = sorted(
            (e for e in events if not e.all_day and e.start is not None),
            key=lambda e: e.start,
        )
        all_day = [e for e in events if e.all_day]
        by_day: dict[date, list[Any]] = {}
        for event in timed:
            day = event.start.astimezone(tz).date()
            if today <= day < today + timedelta(days=DAYS):
                by_day.setdefault(day, []).append(event)
        shown = 0
        listed: set[date] = set()
        for offset in range(DAYS):
            day = today + timedelta(days=offset)
            day_events = by_day.get(day, [])
            if not day_events or shown >= _WEEK_MAX:
                continue
            listed.add(day)
            lines.append(f"{_day_label(day, today)}:")
            for event in day_events[:_PER_DAY_MAX]:
                lines.append(_event_line(event, tz))
                shown += 1
            if len(day_events) > _PER_DAY_MAX:
                lines.append(f"- …and {len(day_events) - _PER_DAY_MAX} more")
        last = max((d for d in by_day if d in listed), default=None)
        if last is not None and (len(events) >= read_cap or any(d > last for d in by_day)):
            # A busy week: say where the list stops, so a later day reads as
            # not listed rather than clear.
            lines.append(f"Calendar cut short after {_day_label(last, today)}: later meetings are not listed.")
        if all_day:
            titles = ", ".join(" ".join(str(e.title).split())[:80] for e in all_day[:5])
            lines.append(f"All-day this week: {titles}")
        if shown == 0 and not all_day:
            lines.append("Calendar: no meetings this week.")
    if with_due and due_soon:
        lines.append("")
        lines.append("DUE THIS WEEK (what the reader owes)")
        for item in due_soon[:10]:
            state = str(item.get("state") or "")
            when = "overdue" if state == "overdue" else str(item.get("due_date") or "")
            lines.append(f"- {item.get('description', '')} ({when})")
    return "\n".join(lines)
