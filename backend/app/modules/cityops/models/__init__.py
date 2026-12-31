"""City operations (Sprint 23): the launch plan per district and the replica heartbeat."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, SmallInteger, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

UUIDType = PG_UUID(as_uuid=True)


class CityPlan(IdMixin, TimestampMixin, Base):
    __tablename__ = "city_plans"
    __table_args__ = (UniqueConstraint("district_id", name="city_plans_district_id_key"),)

    district_id: Mapped[UUID] = mapped_column(
        UUIDType, ForeignKey("admin_areas.id", ondelete="CASCADE")
    )
    stage: Mapped[str] = mapped_column(String(8))
    shop_target: Mapped[int] = mapped_column(Integer)
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL")
    )


class ReplicaHeartbeat(Base):
    __tablename__ = "replica_heartbeat"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
