import asyncio
import json
from typing import cast
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from documind.api.dependencies import get_answer_model, get_embeddings
from documind.conversations.messages import ConversationChangedError, append_conversation_turn
from documind.conversations.questions import StandaloneQuestion
from documind.core.config import Settings
from documind.db.session import create_database_engine, create_session_factory
from documind.documents.answer_generation import GeneratedAnswer
from documind.documents.answers import INSUFFICIENT_CONTEXT_ANSWER
from documind.models.conversation_citation import ConversationCitation
from documind.models.conversation_message import ConversationMessage
from documind.models.document import Document, DocumentStatus
from documind.models.document_chunk import DocumentChunk
from documind.schemas.document_answer import DocumentAnswerResponse, DocumentAnswerSource

pytestmark = pytest.mark.integration


@pytest.fixture
def embeddings() -> MagicMock:
    provider = MagicMock(spec=Embeddings)
    provider.aembed_query.return_value = [1.0] + [0.0] * 1535
    return provider


@pytest.fixture
def answer_model() -> MagicMock:
    model = MagicMock(spec=ChatOpenAI)
    model.with_structured_output.return_value.ainvoke = AsyncMock(
        return_value=GeneratedAnswer(
            answer="Passage 1 [chunk 1].",
            has_supporting_context=True,
            cited_chunk_indexes=[1],
        )
    )
    return model


@pytest.fixture
def answer_client(
    authenticated_client: TestClient, embeddings: MagicMock, answer_model: MagicMock
) -> TestClient:
    application = cast(FastAPI, authenticated_client.app)
    application.dependency_overrides[get_embeddings] = lambda: embeddings
    application.dependency_overrides[get_answer_model] = lambda: answer_model
    application.state.settings.retrieval_top_k = 2
    return authenticated_client


@pytest.fixture
def document_id(answer_client: TestClient, integration_database_engine: Engine) -> UUID:
    owner_id = UUID(answer_client.get("/auth/me").json()["id"])
    with Session(integration_database_engine) as session:
        document = Document(
            owner_id=owner_id,
            original_filename="search.pdf",
            storage_key=f"documents/{uuid4()}.pdf",
            content_type="application/pdf",
            size_bytes=100,
            status=DocumentStatus.READY,
        )
        session.add(document)
        session.flush()
        for index, coordinates in enumerate([(0.0, 1.0), (1.0, 0.0), (-1.0, 0.0)]):
            session.add(
                DocumentChunk(
                    document_id=document.id,
                    chunk_index=index,
                    page_number=index + 1,
                    text=f"Passage {index}",
                    embedding=list(coordinates) + [0.0] * 1534,
                )
            )
        other_document = Document(
            owner_id=owner_id,
            original_filename="other.pdf",
            storage_key=f"documents/{uuid4()}.pdf",
            content_type="application/pdf",
            size_bytes=100,
            status=DocumentStatus.READY,
        )
        session.add(other_document)
        session.flush()
        session.add(
            DocumentChunk(
                document_id=other_document.id,
                chunk_index=0,
                page_number=1,
                text="This other document must not appear.",
                embedding=[1.0] + [0.0] * 1535,
            )
        )
        session.commit()
        return document.id


def test_answer_uses_retrieved_passages_and_returns_stored_sources(
    answer_client: TestClient, document_id: UUID, embeddings: MagicMock, answer_model: MagicMock
) -> None:
    response = answer_client.post(
        f"/documents/{document_id}/answer", json={"question": "  Question  "}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {
        "answer": "Passage 1 [chunk 1].",
        "sources": [
            {
                "document_id": str(document_id),
                "chunk_index": 1,
                "page_number": 2,
                "text": "Passage 1",
            }
        ],
    }
    embeddings.aembed_query.assert_awaited_once_with("Question")
    invocation = answer_model.with_structured_output.return_value.ainvoke
    invocation.assert_awaited_once()
    context = json.loads(invocation.call_args.args[0][1].content)
    assert context == {
        "question": "Question",
        "passages": [
            {"chunk_index": 1, "page_number": 2, "text": "Passage 1"},
            {"chunk_index": 0, "page_number": 1, "text": "Passage 0"},
        ],
    }


def test_foreign_and_missing_documents_do_not_call_models(
    other_authenticated_client: TestClient,
    document_id: UUID,
    embeddings: MagicMock,
    answer_model: MagicMock,
) -> None:
    application = cast(FastAPI, other_authenticated_client.app)
    application.dependency_overrides[get_embeddings] = lambda: embeddings
    application.dependency_overrides[get_answer_model] = lambda: answer_model
    for target_id in [document_id, uuid4()]:
        response = other_authenticated_client.post(
            f"/documents/{target_id}/answer", json={"question": "Question"}
        )
        assert response.status_code == 404
        assert response.json() == {"detail": "Document not found"}
    embeddings.aembed_query.assert_not_awaited()
    answer_model.with_structured_output.assert_not_called()


@pytest.mark.parametrize(
    "document_status",
    [status for status in DocumentStatus if status != DocumentStatus.READY],
)
def test_unready_documents_do_not_call_models(
    answer_client: TestClient,
    document_id: UUID,
    embeddings: MagicMock,
    answer_model: MagicMock,
    integration_database_engine: Engine,
    document_status: DocumentStatus,
) -> None:
    with Session(integration_database_engine) as session:
        document = session.get(Document, document_id)
        assert document is not None
        document.status = document_status
        session.commit()
    response = answer_client.post(f"/documents/{document_id}/answer", json={"question": "Question"})
    assert response.status_code == 409
    assert response.json() == {"detail": "Document is not ready for questions"}
    embeddings.aembed_query.assert_not_awaited()
    answer_model.with_structured_output.assert_not_called()


def test_empty_retrieval_skips_generation(
    answer_client: TestClient,
    document_id: UUID,
    answer_model: MagicMock,
    integration_database_engine: Engine,
) -> None:
    with Session(integration_database_engine) as session:
        session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        session.commit()
    response = answer_client.post(f"/documents/{document_id}/answer", json={"question": "Question"})
    assert response.status_code == 200
    assert response.json() == {"answer": INSUFFICIENT_CONTEXT_ANSWER, "sources": []}
    answer_model.with_structured_output.assert_not_called()


def test_insufficient_context_discards_generated_text(
    answer_client: TestClient, document_id: UUID, answer_model: MagicMock
) -> None:
    answer_model.with_structured_output.return_value.ainvoke.return_value = GeneratedAnswer(
        answer="Untrusted model text.", has_supporting_context=False, cited_chunk_indexes=[]
    )
    response = answer_client.post(f"/documents/{document_id}/answer", json={"question": "Question"})
    assert response.status_code == 200
    assert response.json() == {"answer": INSUFFICIENT_CONTEXT_ANSWER, "sources": []}


def test_citation_to_unretrieved_stored_chunk_is_rejected(
    answer_client: TestClient, document_id: UUID, answer_model: MagicMock
) -> None:
    answer_model.with_structured_output.return_value.ainvoke.return_value = GeneratedAnswer(
        answer="Not supplied to the model [chunk 2].",
        has_supporting_context=True,
        cited_chunk_indexes=[2],
    )
    response = answer_client.post(f"/documents/{document_id}/answer", json={"question": "Question"})
    assert response.status_code == 502
    assert response.json() == {"detail": "A valid answer could not be generated"}


def test_follow_up_retrieves_using_history_and_preserves_original_question(
    answer_client: TestClient,
    document_id: UUID,
    answer_model: MagicMock,
    embeddings: MagicMock,
) -> None:
    first = answer_client.post(
        f"/documents/{document_id}/answer", json={"question": "Describe the policy"}
    )
    assert first.status_code == 200
    invocation = answer_model.with_structured_output.return_value.ainvoke
    invocation.side_effect = [
        StandaloneQuestion(question="When does the policy apply?"),
        GeneratedAnswer(
            answer="Passage 1 [chunk 1].", has_supporting_context=True, cited_chunk_indexes=[1]
        ),
    ]
    second = answer_client.post(
        f"/documents/{document_id}/answer", json={"question": "When does it apply?"}
    )
    assert second.status_code == 200, second.text
    assert embeddings.aembed_query.call_args.args[0] == "When does the policy apply?"
    rewrite_context = json.loads(invocation.call_args_list[1].args[0][1].content)
    assert [message["role"] for message in rewrite_context["conversation"]] == ["user", "assistant"]
    assert rewrite_context["conversation"][0]["content"] == "Describe the policy"
    history = answer_client.get(f"/documents/{document_id}/history").json()
    assert [message["position"] for message in history["messages"]] == [1, 2, 3, 4]
    assert history["messages"][2]["content"] == "When does it apply?"
    assert history["messages"][3]["citations"] == [
        {"chunk_index": 1, "page_number": 2, "text": "Passage 1"}
    ]
    page = answer_client.get(f"/documents/{document_id}/history?limit=2").json()
    assert [message["position"] for message in page["messages"]] == [3, 4]
    assert page["has_more"] is True
    older = answer_client.get(
        f"/documents/{document_id}/history?limit=2&before_position={page['next_before_position']}"
    ).json()
    assert [message["position"] for message in older["messages"]] == [1, 2]
    assert older["has_more"] is False


def test_history_is_private_and_empty_for_a_new_document(
    answer_client: TestClient,
    other_authenticated_client: TestClient,
    document_id: UUID,
) -> None:
    history = answer_client.get(f"/documents/{document_id}/history")
    assert history.status_code == 200
    assert history.json()["messages"] == []
    for target in [document_id, uuid4()]:
        response = other_authenticated_client.get(f"/documents/{target}/history")
        assert response.status_code == 404


def test_invalid_answer_leaves_no_messages(
    answer_client: TestClient,
    document_id: UUID,
    answer_model: MagicMock,
) -> None:
    answer_model.with_structured_output.return_value.ainvoke.return_value = GeneratedAnswer(
        answer="Invented [chunk 99].",
        has_supporting_context=True,
        cited_chunk_indexes=[99],
    )
    response = answer_client.post(f"/documents/{document_id}/answer", json={"question": "Question"})
    assert response.status_code == 502
    assert answer_client.get(f"/documents/{document_id}/history").json()["messages"] == []


def test_document_deletion_cascades_to_history_and_citations(
    answer_client: TestClient,
    document_id: UUID,
    integration_database_engine: Engine,
) -> None:
    response = answer_client.post(f"/documents/{document_id}/answer", json={"question": "Question"})
    assert response.status_code == 200
    with Session(integration_database_engine) as session:
        message_ids = list(
            session.scalars(
                select(ConversationMessage.id).where(ConversationMessage.document_id == document_id)
            )
        )
        assert len(message_ids) == 2
        assert (
            session.scalar(
                select(func.count())
                .select_from(ConversationCitation)
                .where(ConversationCitation.message_id.in_(message_ids))
            )
            == 1
        )
        session.execute(delete(Document).where(Document.id == document_id))
        session.commit()
        assert (
            session.scalar(
                select(func.count())
                .select_from(ConversationMessage)
                .where(ConversationMessage.document_id == document_id)
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(ConversationCitation)
                .where(ConversationCitation.message_id.in_(message_ids))
            )
            == 0
        )


def test_simultaneous_replies_save_only_one_complete_turn(
    answer_client: TestClient,
    document_id: UUID,
    integration_settings: Settings,
) -> None:
    owner_id = UUID(answer_client.get("/auth/me").json()["id"])
    answer = DocumentAnswerResponse(
        answer="Supported [chunk 1].",
        sources=[
            DocumentAnswerSource(
                document_id=document_id, chunk_index=1, page_number=2, text="Passage 1"
            )
        ],
    )

    async def save_competing_replies() -> list[bool | BaseException]:
        engine = create_database_engine(integration_settings)
        factory = create_session_factory(engine)

        async def save_reply() -> bool:
            async with factory() as session:
                return await append_conversation_turn(
                    session,
                    document_id,
                    owner_id,
                    "Question",
                    answer,
                    0,
                )

        try:
            outcomes = await asyncio.gather(save_reply(), save_reply(), return_exceptions=True)
            return list(outcomes)
        finally:
            await engine.dispose()

    outcomes = asyncio.run(save_competing_replies())
    assert outcomes.count(True) == 1
    assert sum(isinstance(outcome, ConversationChangedError) for outcome in outcomes) == 1
    history = answer_client.get(f"/documents/{document_id}/history").json()
    assert [message["position"] for message in history["messages"]] == [1, 2]
    assert len(history["messages"][1]["citations"]) == 1
