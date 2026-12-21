from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from documind.documents.search import DocumentNotReadyError
from documind.models.conversation_citation import ConversationCitation
from documind.models.conversation_message import ConversationMessage, MessageRole
from documind.models.document import Document, DocumentStatus
from documind.schemas.document_answer import DocumentAnswerResponse


class ConversationChangedError(Exception):
    pass


async def get_last_message_position(
    database_session: AsyncSession,
    document_id: UUID,
) -> int:
    statement = select(func.coalesce(func.max(ConversationMessage.position), 0)).where(
        ConversationMessage.document_id == document_id
    )
    result = await database_session.execute(statement)
    return int(result.scalar_one())


async def append_conversation_turn(
    database_session: AsyncSession,
    document_id: UUID,
    owner_id: UUID,
    question: str,
    answer: DocumentAnswerResponse,
    expected_last_position: int,
) -> bool:
    if expected_last_position < 0:
        raise ValueError("Expected message position must not be negative")

    if any(source.document_id != document_id for source in answer.sources):
        raise ValueError("Answer citations must belong to the conversation's document")

    async with database_session.begin():
        document_statement = (
            select(Document)
            .where(
                Document.id == document_id,
                Document.owner_id == owner_id,
            )
            .with_for_update()
        )
        document_result = await database_session.execute(document_statement)
        document = document_result.scalar_one_or_none()
        if document is None:
            return False
        if document.status != DocumentStatus.READY:
            raise DocumentNotReadyError("Document is not ready for questions")

        current_last_position = await get_last_message_position(
            database_session=database_session,
            document_id=document_id,
        )

        if current_last_position != expected_last_position:
            raise ConversationChangedError("Conversation changed while the answer was generated")

        user_message = ConversationMessage(
            document_id=document_id,
            position=current_last_position + 1,
            role=MessageRole.USER,
            content=question,
        )
        assistant_message = ConversationMessage(
            document_id=document_id,
            position=current_last_position + 2,
            role=MessageRole.ASSISTANT,
            content=answer.answer,
        )
        database_session.add_all([user_message, assistant_message])
        await database_session.flush()

        citations = [
            ConversationCitation(
                message_id=assistant_message.id,
                position=position,
                chunk_index=source.chunk_index,
                page_number=source.page_number,
                text=source.text,
            )
            for position, source in enumerate(answer.sources, start=1)
        ]
        database_session.add_all(citations)

    return True
