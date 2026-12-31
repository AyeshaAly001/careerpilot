from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def new_id() -> str:
    return uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


def pk() -> Mapped[str]:
    return mapped_column(primary_key=True, default=new_id)


def owner() -> Mapped[str]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=now)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(primary_key=True)
    email: Mapped[str | None]
    is_guest: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()


class CV(Base):
    __tablename__ = "cvs"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = owner()
    filename: Mapped[str]
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="processing")  # processing | ready | failed
    error: Mapped[str | None]
    profile: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class Chunk(Base):
    """Source of truth for retrieval; the vector index can be rebuilt from these rows."""

    __tablename__ = "chunks"
    id: Mapped[str] = pk()
    cv_id: Mapped[str] = mapped_column(ForeignKey("cvs.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int]
    section: Mapped[str]
    page: Mapped[int]
    text: Mapped[str] = mapped_column(Text)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = owner()
    cv_id: Mapped[str | None] = mapped_column(ForeignKey("cvs.id", ondelete="SET NULL"))
    title: Mapped[str]
    company: Mapped[str | None]
    description: Mapped[str] = mapped_column(Text)
    score: Mapped[int]
    report: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = owner()
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    kind: Mapped[str]  # technical | hr
    role: Mapped[str]
    status: Mapped[str] = mapped_column(default="active")  # active | completed
    turns: Mapped[list] = mapped_column(JSON, default=list)
    report: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = owner()
    kind: Mapped[str]  # cv | mentor
    title: Mapped[str]
    created_at: Mapped[datetime] = created()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = pk()
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict | None] = mapped_column(JSON)  # sources and tool activity
    created_at: Mapped[datetime] = created()


class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = owner()
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class Roadmap(Base):
    __tablename__ = "roadmaps"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = owner()
    goal: Mapped[str]
    plan: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class LLMCall(Base):
    """One row per provider attempt. Drives usage limits and the observability page."""

    __tablename__ = "llm_calls"
    id: Mapped[str] = pk()
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    task: Mapped[str]
    provider: Mapped[str]
    model: Mapped[str]
    ok: Mapped[bool]
    error: Mapped[str | None]
    prompt_tokens: Mapped[int] = mapped_column(default=0)
    completion_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int]
    first_token_ms: Mapped[int | None]
    created_at: Mapped[datetime] = created()
    __table_args__ = (Index("ix_llm_calls_user_created", "user_id", "created_at"),)
