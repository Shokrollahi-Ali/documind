import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from documind.conversations.history import load_conversation
from documind.conversations.messages import ConversationChangedError, append_conversation_turn
from documind.models.conversation_citation import ConversationCitation
from documind.models.conversation_message import ConversationMessage, MessageRole
from documind.models.document import DocumentStatus
from documind.schemas.document_answer import DocumentAnswerResponse, DocumentAnswerSource


def test_history_pages_are_chronological_and_include_citations() -> None:
    document_id, owner_id = uuid4(), uuid4()
    messages = [
        ConversationMessage(
            id=uuid4(),
            document_id=document_id,
            position=position,
            role=MessageRole.ASSISTANT if position % 2 == 0 else MessageRole.USER,
            content=f"Message {position}",
            created_at=datetime.now(UTC),
        )
        for position in [4, 3, 2]
    ]
    citation = ConversationCitation(
        message_id=messages[0].id,
        position=1,
        chunk_index=7,
        page_number=2,
        text="Evidence",
    )
    session = AsyncMock(spec=AsyncSession)
    message_result, citation_result = MagicMock(), MagicMock()
    message_result.scalars.return_value.all.return_value = messages
    citation_result.scalars.return_value = [citation]
    session.execute.side_effect = [message_result, citation_result]
    with patch("documind.conversations.history.get_document", return_value=MagicMock()):
        history = asyncio.run(load_conversation(session, document_id, owner_id, 2, 5))
    assert history is not None
    assert [message.position for message in history.messages] == [3, 4]
    assert history.messages[0].citations == []
    assert history.messages[1].citations[0].text == "Evidence"
    assert history.has_more is True
    assert history.next_before_position == 3
    statement = session.execute.call_args_list[0].args[0]
    parameters = statement.compile().params
    assert document_id in parameters.values()
    assert 5 in parameters.values()
    assert "DESC" in str(statement)


def test_history_checks_ownership_before_reading_messages() -> None:
    session = AsyncMock(spec=AsyncSession)
    with patch("documind.conversations.history.get_document", return_value=None):
        assert asyncio.run(load_conversation(session, uuid4(), uuid4(), 2)) is None
    session.execute.assert_not_awaited()


@pytest.mark.parametrize("last_position", [0, 2])
def test_save_locks_document_and_rejects_stale_history(last_position: int) -> None:
    session = AsyncMock(spec=AsyncSession)
    session.begin = MagicMock(return_value=AsyncMock())
    result = MagicMock()
    result.scalar_one_or_none.return_value.status = DocumentStatus.READY
    session.execute.return_value = result
    document_id = uuid4()
    answer = DocumentAnswerResponse(
        answer="Answer [chunk 1].",
        sources=[
            DocumentAnswerSource(
                document_id=document_id, chunk_index=1, page_number=2, text="Evidence"
            )
        ],
    )
    with patch(
        "documind.conversations.messages.get_last_message_position", return_value=last_position
    ):
        if last_position:
            with pytest.raises(ConversationChangedError):
                asyncio.run(
                    append_conversation_turn(session, document_id, uuid4(), "Question", answer, 0)
                )
            session.add_all.assert_not_called()
        else:
            assert asyncio.run(
                append_conversation_turn(session, document_id, uuid4(), "Question", answer, 0)
            )
            messages = session.add_all.call_args_list[0].args[0]
            citations = session.add_all.call_args_list[1].args[0]
            assert [message.position for message in messages] == [1, 2]
            assert [message.role for message in messages] == [
                MessageRole.USER,
                MessageRole.ASSISTANT,
            ]
            assert citations[0].text == "Evidence"
    assert "FOR UPDATE" in str(session.execute.call_args.args[0])


def test_foreign_citation_is_rejected_before_writing() -> None:
    session = AsyncMock(spec=AsyncSession)
    answer = DocumentAnswerResponse(
        answer="Answer",
        sources=[
            DocumentAnswerSource(
                document_id=uuid4(), chunk_index=1, page_number=1, text="Other document"
            )
        ],
    )
    with pytest.raises(ValueError, match="must belong"):
        asyncio.run(append_conversation_turn(session, uuid4(), uuid4(), "Question", answer, 0))
    session.begin.assert_not_called()
