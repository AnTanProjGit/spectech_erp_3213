from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum as PgEnum,
    Float,
    ForeignKey,
    Identity,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import KnowledgeCategoryEnum


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = {"schema": "rag"}

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[KnowledgeCategoryEnum] = mapped_column(
        PgEnum(KnowledgeCategoryEnum, name="knowledge_category_enum", create_type=False), nullable=False
    )
    date_updated: Mapped[date] = mapped_column(Date, server_default=func.current_date(), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    full_text: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[List[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    source_uri: Mapped[Optional[str]] = mapped_column(Text)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index"),
        {"schema": "rag"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("rag.knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    # Optional fallback column when pgvector extension is not installed
    embedding_fallback: Mapped[Optional[List[float]]] = mapped_column(ARRAY(Float), nullable=True)


class RetrievalLog(Base):
    __tablename__ = "retrieval_logs"
    __table_args__ = {"schema": "rag"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("branch.branches.id"))
    agent_type: Mapped[str] = mapped_column(String(64), nullable=False)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    top_k: Mapped[int] = mapped_column(SmallInteger, default=5, nullable=False)
    matched_chunk_ids: Mapped[List[int]] = mapped_column(ARRAY(BigInteger), default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
