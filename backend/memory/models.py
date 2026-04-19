"""
Memory Models — SQLAlchemy models for the memory subsystem.
Uses the same Base & engine as the rest of the app (SQLite or PostgreSQL).
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


# ── Conversation Turn ──────────────────────────────────────────────────────
# Stores every exchange in a conversation for context retrieval.

class ConversationTurn(Base):
    __tablename__ = "memory_conversations"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user | assistant | system
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_conv_session_created", "session_id", "created_at"),
    )


# ── Entity ─────────────────────────────────────────────────────────────────
# Tracks people, projects, companies, technologies, etc.

class Entity(Base):
    __tablename__ = "memory_entities"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    entity_type: Mapped[str] = mapped_column(
        String(50), index=True
    )  # person | project | company | technology | location
    description: Mapped[str] = mapped_column(Text, default="")
    attributes: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )  # JSON blob for flexible key-value pairs
    mention_count: Mapped[int] = mapped_column(Integer, default=1)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("ix_entity_type_name", "entity_type", "name"),
    )


# ── Extracted Fact ─────────────────────────────────────────────────────────
# Auto-extracted facts from conversation (LLM-powered).

class ExtractedFact(Base):
    __tablename__ = "memory_facts"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    entity_id: Mapped[Optional[str]] = mapped_column(
        String, ForeignKey("memory_entities.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    fact: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.8)
    source_turn_id: Mapped[Optional[str]] = mapped_column(
        String,
        ForeignKey("memory_conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


# ── Embedding Store ────────────────────────────────────────────────────────
# Stores text embeddings for semantic search.
# With SQLite we store the vector as a JSON string and do cosine-sim in Python.
# When pgvector is available the real column type can be swapped in via migration.

class EmbeddingRecord(Base):
    __tablename__ = "memory_embeddings"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    source_type: Mapped[str] = mapped_column(
        String(30)
    )  # conversation | fact | entity
    source_id: Mapped[str] = mapped_column(String, index=True)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )  # JSON-encoded float list
    model: Mapped[str] = mapped_column(
        String(100), default="nomic-embed-text"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
