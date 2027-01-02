"""Repair stories, public questions, marks, views, blocks and reports (Sprint 31, ADR-0048).

A story needs the customer's consent before anyone else can see it. Questions and answers are
public but never name the person who asked."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

STORY_STATUSES = (
    "awaiting_consent",
    "published",
    "declined",
    "withdrawn",
    "hidden",
    "removed",
)
SUBJECT_KINDS = ("post", "arrival", "story")
MARK_KINDS = ("saved", "helpful")
QUESTION_STATUSES = ("published", "hidden", "removed")
TARGET_KINDS = ("question", "answer", "story")
REPORT_REASONS = ("spam", "scam", "offensive", "not_true", "personal_data", "other")
RESOLUTIONS = ("hidden", "dismissed")

UUIDType = PG_UUID(as_uuid=True)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, *, ondelete: str = "RESTRICT") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


class RepairStory(IdMixin, TimestampMixin, Base):
    __tablename__ = "repair_stories"
    __table_args__ = (
        CheckConstraint(_in("status", STORY_STATUSES), name="status"),
        CheckConstraint(_in("lang", ("rw", "en", "fr")), name="lang"),
        CheckConstraint("char_length(title) >= 3", name="title"),
        CheckConstraint("before_media_id <> after_media_id", name="two_photos"),
        CheckConstraint(
            "status <> 'published' OR (consented_at IS NOT NULL AND before_photo_id IS NOT NULL "
            "AND after_photo_id IS NOT NULL)",
            name="consented",
        ),
        Index("uq_repair_stories_ticket", "ticket_id", unique=True),
        Index("ix_repair_stories_business", "business_id", "created_at", "id"),
        Index("ix_repair_stories_customer", "customer_ref", "created_at"),
        Index(
            "ix_repair_stories_live",
            "published_at",
            "id",
            postgresql_where=text("status = 'published'"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("businesses", ondelete="CASCADE"), nullable=False
    )
    ticket_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("tickets", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    author_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", ondelete="SET NULL"))
    category_id: Mapped[UUID] = mapped_column(UUIDType, _fk("categories"), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    body: Mapped[str] = mapped_column(String(600), nullable=False, server_default="")
    lang: Mapped[str] = mapped_column(String(2), nullable=False)
    before_media_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    after_media_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    before_photo_id: Mapped[UUID | None] = mapped_column(UUIDType)
    after_photo_id: Mapped[UUID | None] = mapped_column(UUIDType)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="awaiting_consent"
    )
    consent_version: Mapped[str | None] = mapped_column(String(20))
    consent_lang: Mapped[str | None] = mapped_column(String(2))
    consent_hash: Mapped[str | None] = mapped_column(String(64))
    consent_ip_hash: Mapped[str | None] = mapped_column(String(128))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(200))


class Question(IdMixin, TimestampMixin, Base):
    __tablename__ = "qa_questions"
    __table_args__ = (
        CheckConstraint(_in("subject_kind", SUBJECT_KINDS), name="subject_kind"),
        CheckConstraint(_in("status", QUESTION_STATUSES), name="status"),
        CheckConstraint("char_length(body) >= 3", name="body"),
        Index("ix_qa_questions_subject", "subject_kind", "subject_id", "created_at"),
        Index("ix_qa_questions_business", "business_id", "created_at", "id"),
        Index("ix_qa_questions_author", "author_user_id", "created_at"),
    )

    subject_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    business_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("businesses", ondelete="CASCADE"), nullable=False
    )
    author_user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(String(400), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="published")
    answer_body: Mapped[str | None] = mapped_column(String(600))
    answer_hidden: Mapped[bool] = mapped_column(nullable=False, server_default="false")
    answered_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(200))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mark(IdMixin, TimestampMixin, Base):
    __tablename__ = "content_marks"
    __table_args__ = (
        CheckConstraint(_in("subject_kind", SUBJECT_KINDS), name="subject_kind"),
        CheckConstraint(_in("kind", MARK_KINDS), name="kind"),
        Index("uq_content_marks", "user_id", "subject_kind", "subject_id", "kind", unique=True),
        Index("ix_content_marks_subject", "subject_kind", "subject_id", "kind"),
    )

    user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    subject_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)


class ViewCount(IdMixin, TimestampMixin, Base):
    __tablename__ = "content_view_counts"
    __table_args__ = (
        CheckConstraint(_in("subject_kind", SUBJECT_KINDS), name="subject_kind"),
        Index("uq_content_view_counts", "subject_kind", "subject_id", unique=True),
    )

    subject_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    views: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class ViewSeen(IdMixin, TimestampMixin, Base):
    """One row per visitor per item per day, kept two days: only to count a person once."""

    __tablename__ = "content_view_seen"
    __table_args__ = (
        Index("uq_content_view_seen", "subject_kind", "subject_id", "day", "visitor", unique=True),
        Index("ix_content_view_seen_day", "day"),
    )

    subject_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    visitor: Mapped[str] = mapped_column(String(64), nullable=False)


class Block(IdMixin, TimestampMixin, Base):
    """Either a person hiding another person (`user_id`), or a shop refusing one (`business_id`)."""

    __tablename__ = "community_blocks"
    __table_args__ = (
        CheckConstraint("num_nonnulls(user_id, business_id) = 1", name="one_blocker"),
        Index(
            "uq_community_blocks_user",
            "user_id",
            "blocked_user_id",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "uq_community_blocks_shop",
            "business_id",
            "blocked_user_id",
            unique=True,
            postgresql_where=text("business_id IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", ondelete="CASCADE"))
    business_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("businesses", ondelete="CASCADE")
    )
    blocked_user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    note: Mapped[str] = mapped_column(String(80), nullable=False, server_default="")


class CommunityReport(IdMixin, TimestampMixin, Base):
    __tablename__ = "community_reports"
    __table_args__ = (
        CheckConstraint(_in("target_kind", TARGET_KINDS), name="target_kind"),
        CheckConstraint(_in("reason", REPORT_REASONS), name="reason"),
        Index("uq_community_reports", "target_kind", "target_id", "reporter_user_id", unique=True),
        Index(
            "ix_community_reports_open", "created_at", postgresql_where=text("resolved_at IS NULL")
        ),
    )

    target_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    target_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    reporter_user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(String(10))
