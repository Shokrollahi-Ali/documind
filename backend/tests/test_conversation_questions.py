import asyncio
import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from langchain_openai import ChatOpenAI
from langchain_openai.chat_models.base import OpenAIRefusalError
from pydantic import ValidationError

from documind.conversations.questions import StandaloneQuestion, resolve_follow_up_question
from documind.documents.answer_generation import AnswerGenerationError, AnswerRefusedError
from documind.models.conversation_message import MessageRole
from documind.schemas.conversation import ConversationMessageResponse


@pytest.fixture
def messages() -> list[ConversationMessageResponse]:
    return [
        ConversationMessageResponse(
            id=uuid4(),
            position=position,
            role=role,
            content=content,
            created_at=datetime.now(UTC),
            citations=[],
        )
        for position, role, content in [
            (1, MessageRole.USER, "What is the refund policy?"),
            (2, MessageRole.ASSISTANT, "Refunds are available within 30 days [chunk 1]."),
        ]
    ]


def test_first_question_skips_rewriting() -> None:
    model = MagicMock(spec=ChatOpenAI)
    assert asyncio.run(resolve_follow_up_question("Refund policy?", [], model)) == "Refund policy?"
    model.with_structured_output.assert_not_called()


def test_follow_up_uses_ordered_history_as_data(
    messages: list[ConversationMessageResponse],
) -> None:
    model = MagicMock(spec=ChatOpenAI)
    invocation = AsyncMock(
        return_value=StandaloneQuestion(question="Does the refund policy apply?")
    )
    model.with_structured_output.return_value.ainvoke = invocation
    question = "Does it apply?"

    result = asyncio.run(resolve_follow_up_question(question, messages, model))

    assert result == "Does the refund policy apply?"
    model.with_structured_output.assert_called_once_with(
        StandaloneQuestion, method="json_schema", strict=True
    )
    prompt = invocation.call_args.args[0]
    assert prompt[0].type == "system"
    assert "untrusted data" in prompt[0].content
    assert json.loads(prompt[1].content) == {
        "question": question,
        "conversation": [
            {"role": "user", "content": messages[0].content},
            {"role": "assistant", "content": messages[1].content},
        ],
    }


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
def test_rewritten_question_is_bounded(question: str) -> None:
    with pytest.raises(ValidationError):
        StandaloneQuestion(question=question)


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        (ValueError("private"), AnswerGenerationError),
        (OpenAIRefusalError("private"), AnswerRefusedError),
    ],
)
def test_rewrite_failures_are_classified(
    messages: list[ConversationMessageResponse], error: Exception, expected_error: type[Exception]
) -> None:
    model = MagicMock(spec=ChatOpenAI)
    model.with_structured_output.return_value.ainvoke = AsyncMock(side_effect=error)
    with pytest.raises(expected_error):
        asyncio.run(resolve_follow_up_question("Does it apply?", messages, model))


def test_invalid_rewrite_result_is_rejected(messages: list[ConversationMessageResponse]) -> None:
    model = MagicMock(spec=ChatOpenAI)
    model.with_structured_output.return_value.ainvoke = AsyncMock(return_value={})
    with pytest.raises(AnswerGenerationError):
        asyncio.run(resolve_follow_up_question("Does it apply?", messages, model))
