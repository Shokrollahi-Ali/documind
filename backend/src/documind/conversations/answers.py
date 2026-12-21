from uuid import UUID

from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from documind.conversations.history import load_conversation
from documind.conversations.messages import append_conversation_turn
from documind.conversations.questions import resolve_follow_up_question
from documind.documents.answers import answer_document
from documind.documents.search import DocumentNotFoundError, DocumentNotReadyError
from documind.documents.service import get_document
from documind.models.document import DocumentStatus
from documind.schemas.document_answer import DocumentAnswerResponse


async def answer_conversation(
    session_factory: async_sessionmaker[AsyncSession],
    document_id: UUID,
    owner_id: UUID,
    question: str,
    embeddings: Embeddings,
    model: ChatOpenAI,
    *,
    limit: int,
    history_max_turns: int,
) -> DocumentAnswerResponse:
    question = question.strip()
    if not question:
        raise ValueError("Question must not be empty")
    if history_max_turns <= 0:
        raise ValueError("History turn limit must be positive")

    async with session_factory() as database_session:
        document = await get_document(database_session, document_id, owner_id)
        if document is None:
            raise DocumentNotFoundError("Document not found")
        if document.status != DocumentStatus.READY:
            raise DocumentNotReadyError("Document is not ready for questions")

        history = await load_conversation(
            database_session=database_session,
            document_id=document_id,
            owner_id=owner_id,
            limit=history_max_turns * 2,
        )
        if history is None:
            raise DocumentNotFoundError("Document not found")

    expected_last_position = history.messages[-1].position if history.messages else 0
    standalone_question = await resolve_follow_up_question(question, history.messages, model)
    answer = await answer_document(
        session_factory=session_factory,
        document_id=document_id,
        owner_id=owner_id,
        question=standalone_question,
        embeddings=embeddings,
        model=model,
        limit=limit,
    )

    async with session_factory() as database_session:
        saved = await append_conversation_turn(
            database_session=database_session,
            document_id=document_id,
            owner_id=owner_id,
            question=question,
            answer=answer,
            expected_last_position=expected_last_position,
        )
        if not saved:
            raise DocumentNotFoundError("Document not found")

    return answer
