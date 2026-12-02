from typing import Any

from openexecutive.providers.registry import thinking_dropped_from


def test_thinking_after_a_changed_message_is_left_out_and_the_callers_turns_stay() -> None:
    early = {"role": "assistant", "content": [
        {"type": "thinking", "thinking": "", "signature": "a"}, {"type": "tool_use", "id": "1", "name": "x", "input": {}},
    ]}
    late = {"role": "assistant", "content": [
        {"type": "redacted_thinking", "data": "z"},
        {"type": "thinking", "thinking": "", "signature": "b"},
        {"type": "tool_use", "id": "2", "name": "x", "input": {}},
    ]}
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": "go"}, early, {"role": "user", "content": [{"type": "tool_result"}]}, late,
        {"role": "assistant", "content": "plain text"},
    ]
    thinking_dropped_from(messages, 2)
    assert messages[1] is early  # before the change: still valid, untouched
    assert [b["type"] for b in messages[3]["content"]] == ["tool_use"]
    assert len(late["content"]) == 3  # a new dict, not edited in place
    assert messages[4]["content"] == "plain text"
