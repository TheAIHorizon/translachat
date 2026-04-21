"""SQLAlchemy models for v1 persistence.

Schema:
  rooms         — one row per persistent room (ephemeral rooms never hit the DB)
  messages      — one row per chat message
  translations  — one row per (message, target_lang, model_key)

pgvector is enabled in init-db.sql so v4 (block embeddings) can add a vector
column to a future `blocks` table without a migration dance.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Room(Base):
    __tablename__ = "rooms"

    # Room code (lowercased) — stable URL identifier.
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    # argon2id hash of the passphrase. NULL while room is ephemeral.
    passphrase_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    persistent: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="room", cascade="all, delete-orphan", order_by="Message.ts"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # uuid as str
    room_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source_lang: Mapped[str] = mapped_column(String(16), nullable=False)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    room: Mapped[Room] = relationship(back_populates="messages")
    translations: Mapped[list["Translation"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    room_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime: Mapped[str | None] = mapped_column(String(120), nullable=True)
    uploaded_by_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_name: Mapped[str] = mapped_column(String(120), nullable=False)
    original_lang: Mapped[str | None] = mapped_column(String(16), nullable=True)
    backend: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    bytes_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    canonical_md: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    blocks: Mapped[list["Block"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Block.order"
    )


class Block(Base):
    __tablename__ = "blocks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # Forge-style "b_xxxxxxx"
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # heading/paragraph/list_item/…
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Original text as first imported from Forge; enables "revert" and diff in v3.
    original_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    auth_lang: Mapped[str | None] = mapped_column(String(16), nullable=True)  # v3 tracks edits
    detected_lang: Mapped[str | None] = mapped_column(String(16), nullable=True)
    edited_by_uid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document] = relationship(back_populates="blocks")
    translations: Mapped[list["BlockTranslation"]] = relationship(
        back_populates="block", cascade="all, delete-orphan"
    )


class BlockTranslation(Base):
    __tablename__ = "block_translations"
    __table_args__ = (
        UniqueConstraint("block_id", "target_lang", name="uq_block_trans_lang"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    block_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("blocks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_lang: Mapped[str] = mapped_column(String(40), nullable=False)
    model_key: Mapped[str] = mapped_column(String(80), nullable=False)
    model_label: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    block: Mapped[Block] = relationship(back_populates="translations")


class Translation(Base):
    __tablename__ = "translations"
    __table_args__ = (
        UniqueConstraint("message_id", "target_lang", "model_key", name="uq_trans_msg_target_model"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_lang: Mapped[str] = mapped_column(String(40), nullable=False)
    model_key: Mapped[str] = mapped_column(String(80), nullable=False)
    model_label: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    message: Mapped[Message] = relationship(back_populates="translations")
