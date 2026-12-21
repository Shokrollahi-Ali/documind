from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from documind.db.base import Base


class ConversationCitation(Base):
    __tablename__ = "conversation_citations"
    __table_args__ = (
        UniqueConstraint("message_id", "position"),
        CheckConstraint("position > 0", name="positive_position"),
        CheckConstraint("chunk_index >= 0", name="nonnegative_chunk_index"),
        CheckConstraint("page_number > 0", name="positive_page_number"),
        CheckConstraint("length(trim(text)) > 0", name="nonempty_text"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversation_messages.id", ondelete="CASCADE"),
    )
    position: Mapped[int] = mapped_column(Integer)
    chunk_index: Mapped[int] = mapped_column(Integer)
    page_number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
