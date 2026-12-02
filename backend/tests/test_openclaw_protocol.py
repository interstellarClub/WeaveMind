from datetime import UTC, datetime

from app.integrations.openclaw.protocol import QQChannelEvent


def test_qq_text_event_contract() -> None:
    event = QQChannelEvent.model_validate(
        {
            "account_id": "qq-main",
            "event_id": "event-1",
            "sender_open_id": "open-id-1",
            "conversation_id": "conversation-1",
            "conversation_type": "c2c",
            "message_type": "text",
            "text": "记录一下：知识管理应该主动发现矛盾",
            "received_at": datetime(2026, 12, 3, tzinfo=UTC).isoformat(),
        }
    )

    assert event.provider == "qqbot"
    assert event.attachments == []

