import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from documind.conversations.answers import answer_conversation
from documind.conversations.messages import ConversationChangedError
from documind.documents.answer_generation import AnswerGenerationError
from documind.documents.search import DocumentNotFoundError, DocumentNotReadyError
from documind.models.conversation_message import MessageRole
from documind.models.document import DocumentStatus
from documind.schemas.conversation import ConversationDetailResponse, ConversationMessageResponse
from documind.schemas.document_answer import DocumentAnswerResponse


@pytest.fixture
def services() -> Iterator[dict[str, AsyncMock]]:
    with (
        patch("documind.conversations.answers.get_document") as document,
        patch("documind.conversations.answers.load_conversation") as history,
        patch("documind.conversations.answers.resolve_follow_up_question") as rewrite,
        patch("documind.conversations.answers.answer_document") as answer,
        patch("documind.conversations.answers.append_conversation_turn") as save,
    ):
        document.return_value.status = DocumentStatus.READY
        history.return_value = ConversationDetailResponse(
            document_id=uuid4(), messages=[], has_more=False, next_before_position=None
        )
        rewrite.return_value = "What is the refund policy's deadline?"
        answer.return_value = DocumentAnswerResponse(answer="Thirty days.", sources=[])
        save.return_value = True
        yield {
            "document": document,
            "history": history,
            "rewrite": rewrite,
            "answer": answer,
            "save": save,
        }


def test_uses_resolved_question_but_saves_original_and_snapshot_position(
    services: dict[str, AsyncMock],
) -> None:
    document_id, owner_id = uuid4(), uuid4()
    factory = MagicMock()
    model, embeddings = MagicMock(), MagicMock()
    history = services["history"].return_value
    history.messages = [
        ConversationMessageResponse(
            id=uuid4(),
            position=position,
            role=role,
            content=content,
            created_at=datetime.now(UTC),
            citations=[],
        )
        for position, role, content in [
            (3, MessageRole.USER, "Refund policy?"),
            (4, MessageRole.ASSISTANT, "Thirty days."),
        ]
    ]

    result = asyncio.run(
        answer_conversation(
            factory,
            document_id,
            owner_id,
            "  What is its deadline?  ",
            embeddings,
            model,
            limit=3,
            history_max_turns=2,
        )
    )

    assert result is services["answer"].return_value
    assert services["history"].call_args.kwargs["limit"] == 4
    services["rewrite"].assert_awaited_once_with("What is its deadline?", history.messages, model)
    services["answer"].assert_awaited_once_with(
        session_factory=factory,
        document_id=document_id,
        owner_id=owner_id,
        question="What is the refund policy's deadline?",
        embeddings=embeddings,
        model=model,
        limit=3,
    )
    saved = services["save"].call_args.kwargs
    assert saved["question"] == "What is its deadline?"
    assert saved["expected_last_position"] == 4
    assert saved["document_id"] == document_id
    assert saved["owner_id"] == owner_id
    assert factory.return_value.__aexit__.await_count == 2


@pytest.mark.parametrize("missing", [True, False])
def test_checks_access_and_readiness_before_calling_models(
    services: dict[str, AsyncMock],
    missing: bool,
) -> None:
    if missing:
        services["document"].return_value = None
    else:
        services["document"].return_value.status = DocumentStatus.PROCESSING
    with pytest.raises(DocumentNotFoundError if missing else DocumentNotReadyError):
        asyncio.run(
            answer_conversation(
                MagicMock(),
                uuid4(),
                uuid4(),
                "Question",
                MagicMock(),
                MagicMock(),
                limit=3,
                history_max_turns=2,
            )
        )
    services["rewrite"].assert_not_awaited()
    services["answer"].assert_not_awaited()
    services["save"].assert_not_awaited()


@pytest.mark.parametrize("stage", ["rewrite", "answer"])
def test_failed_generation_does_not_save_a_partial_turn(
    services: dict[str, AsyncMock],
    stage: str,
) -> None:
    services[stage].side_effect = AnswerGenerationError()
    with pytest.raises(AnswerGenerationError):
        asyncio.run(
            answer_conversation(
                MagicMock(),
                uuid4(),
                uuid4(),
                "Question",
                MagicMock(),
                MagicMock(),
                limit=3,
                history_max_turns=2,
            )
        )
    services["save"].assert_not_awaited()


@pytest.mark.parametrize("deleted", [True, False])
def test_missing_document_or_concurrent_reply_does_not_return_unsaved_answer(
    services: dict[str, AsyncMock],
    deleted: bool,
) -> None:
    if deleted:
        services["save"].return_value = False
    else:
        services["save"].side_effect = ConversationChangedError()
    with pytest.raises(DocumentNotFoundError if deleted else ConversationChangedError):
        asyncio.run(
            answer_conversation(
                MagicMock(),
                uuid4(),
                uuid4(),
                "Question",
                MagicMock(),
                MagicMock(),
                limit=3,
                history_max_turns=2,
            )
        )


def test_first_turn_starts_at_zero(services: dict[str, AsyncMock]) -> None:
    asyncio.run(
        answer_conversation(
            MagicMock(),
            uuid4(),
            uuid4(),
            "Question",
            MagicMock(),
            MagicMock(),
            limit=3,
            history_max_turns=2,
        )
    )
    assert services["save"].call_args.kwargs["expected_last_position"] == 0
