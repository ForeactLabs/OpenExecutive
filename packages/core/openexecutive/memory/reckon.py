"""Reckoning a date or a sum in code, from what the person said.

What the Executive keeps as the person's word must be theirs, so a stored
figure has to be one they wrote. Some figures are worked out from theirs:
"three weeks from today" is a date, "$25 a head for 8" is $200. The model
names the working; this module does it, so what is kept is right by
construction and never the model's guess:

- ``resolve_when`` turns a time they named ("three weeks from today", "in
  10 days", "next Friday", "tomorrow") into a date, counted from when they
  said it, in the workspace's zone.
- ``calculate`` does a sum over numbers ("25 * 8", "2400 / 2"), with only
  + - * / and brackets.
- ``dates_in`` finds every such time in a message, for a check that only
  has the text (the look-back).
"""

from __future__ import annotations

import ast
import calendar
import operator
import re
from datetime import date, datetime, timedelta

_UNITS = {"day": 1, "week": 7, "fortnight": 14}
_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30,
    "a couple of": 2, "couple of": 2, "a few": 3,
}
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_COUNT = r"(\d{1,3}|" + "|".join(sorted((re.escape(w) for w in _WORDS), key=len, reverse=True)) + r")"
_UNIT = r"(days?|weeks?|fortnights?|months?|years?)"
# "in 3 weeks", "three weeks from today", "10 days from now", "two weeks out",
# "5 days later", "a week ago". A bare "3 weeks" says how long, not when.
_SPAN = re.compile(
    rf"\b(?:(in)\s+{_COUNT}\s+{_UNIT}|{_COUNT}\s+{_UNIT}\s+(from\s+(?:today|now)|out|later|ago|from\s+tomorrow))\b"
)
_NEXT_DAY = re.compile(r"\b(next|this|coming)\s+(" + "|".join(_WEEKDAYS) + r")\b")
_NEXT_SPAN = re.compile(r"\bnext\s+(week|month|year)\b")
_DAY = re.compile(r"\b(day after tomorrow|tomorrow|today|tonight|yesterday)\b")


def local_day(said_at: datetime) -> date:
    """The day ``said_at`` falls on where the person is (the workspace's
    zone; UTC when it can't be read)."""
    try:
        from openexecutive.memory.workspace_settings import get_user_timezone

        return said_at.astimezone(get_user_timezone()).date()
    except Exception:  # noqa: BLE001 - a day in UTC beats none.
        return said_at.date()


def _count(raw: str) -> int:
    return int(raw) if raw.isdigit() else _WORDS[raw]


def _add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _shift(day: date, count: int, unit: str) -> date:
    unit = unit.rstrip("s")
    if unit == "month":
        return _add_months(day, count)
    if unit == "year":
        return _add_months(day, 12 * count)
    return day + timedelta(days=count * _UNITS[unit])


def _resolve(text: str, today: date) -> list[tuple[str, date]]:
    """Each time named in ``text`` (casefolded), with its date."""
    found: list[tuple[str, date]] = []
    for m in _SPAN.finditer(text):
        if m.group(1):
            count, unit, tail = m.group(2), m.group(3), ""
        else:
            count, unit, tail = m.group(4), m.group(5), m.group(6) or ""
        start = today + timedelta(days=1) if "tomorrow" in tail else today
        n = _count(count) * (-1 if tail == "ago" else 1)
        found.append((m.group(0), _shift(start, n, unit)))
    for m in _NEXT_DAY.finditer(text):
        target = _WEEKDAYS.index(m.group(2))
        ahead = (target - today.weekday()) % 7
        if m.group(1) == "next" and ahead == 0:
            ahead = 7
        found.append((m.group(0), today + timedelta(days=ahead)))
    for m in _NEXT_SPAN.finditer(text):
        found.append((m.group(0), _shift(today, 1, m.group(1))))
    taken = [(m.start(), m.end()) for m in _SPAN.finditer(text)]
    for m in _DAY.finditer(text):
        if any(a <= m.start() < b for a, b in taken):
            continue  # the "today" of "three weeks from today"
        offset = {"today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2, "yesterday": -1}[m.group(1)]
        found.append((m.group(0), today + timedelta(days=offset)))
    return found


def resolve_when(phrase: str, said_at: datetime) -> date | None:
    """The date ``phrase`` names, counted from the day it was said, or None
    when it names no time this can work out."""
    found = _resolve(" ".join(phrase.casefold().split()), local_day(said_at))
    return found[0][1] if len(found) == 1 else None


def dates_in(text: str, said_at: datetime) -> list[date]:
    """Every date a time named in ``text`` works out to."""
    return [d for _, d in _resolve(" ".join(text.casefold().split()), local_day(said_at))]


def date_numbers(day: date) -> set[str]:
    """How a date's numbers are written: its day, month and year."""
    return {str(day.day), f"{day.day:02d}", str(day.month), f"{day.month:02d}", str(day.year)}


def shown(day: date) -> str:
    """A date as a line keeps it: "Sunday 27 December 2026"."""
    return f"{calendar.day_name[day.weekday()]} {day.day} {calendar.month_name[day.month]} {day.year}"


_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
}
_EXPR = re.compile(r"^[\d\s.,+\-*/x×÷()]+$")


def calculate(expr: str) -> tuple[float, list[float]] | None:
    """``expr``'s value and the numbers it uses, when it is a sum of numbers
    with + - * / (× and ÷ too) and brackets; None otherwise."""
    if not expr or len(expr) > 200 or not _EXPR.match(expr):
        return None
    text = expr.replace("×", "*").replace("x", "*").replace("÷", "/").replace(",", "")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None
    used: list[float] = []

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
            used.append(float(node.value))
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return float(_OPS[type(node.op)](walk(node.left), walk(node.right)))
        raise ValueError("not a sum")

    try:
        value = walk(tree)
    except (ValueError, ZeroDivisionError):
        return None
    return round(value, 2), used
