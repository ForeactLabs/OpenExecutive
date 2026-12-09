"""A picture the person sent in chat, for a model that can't see pictures."""
from __future__ import annotations

from openexecutive.orchestrator.executive import PICTURE_UNSEEN_NOTE, _pictures_as_notes

_PICTURE = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="}}


def test_a_sent_picture_becomes_a_note_and_the_words_stay() -> None:
    messages = [
        {"role": "user", "content": [{"type": "text", "text": "last year's bill"}, _PICTURE]},
    ]
    out = _pictures_as_notes(messages)
    assert out[0]["content"] == [
        {"type": "text", "text": "last year's bill"},
        {"type": "text", "text": PICTURE_UNSEEN_NOTE},
    ]
    # The turn's own messages are left as they were for the next round.
    assert messages[0]["content"][1] is _PICTURE


def test_messages_without_a_picture_pass_through_unchanged() -> None:
    messages = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": [{"type": "text", "text": "hi"}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]},
    ]
    out = _pictures_as_notes(messages)
    assert out == messages
    assert all(a is b for a, b in zip(out, messages, strict=True))
