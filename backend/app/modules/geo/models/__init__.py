from uuid import UUID

from geoalchemy2 import Geography, Geometry
from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

ADMIN_LEVELS = ("province", "district", "sector", "cell", "village")


class AdminArea(IdMixin, TimestampMixin, Base):
    """Administrative hierarchy (province → district → sector → cell → village).

    Districts are the unit of discovery before GPS (ADR-0016). Boundary polygons are optional until
    an official dataset is imported (`scripts/import_admin_areas.py`).
    """

    __tablename__ = "admin_areas"
    __table_args__ = (
        CheckConstraint("level IN ('province','district','sector','cell','village')", name="level"),
        CheckConstraint("country_code ~ '^[A-Z]{2}$'", name="country_code"),
        Index("uq_admin_areas_code", "code", unique=True),
        Index(
            "uq_admin_areas_nisr_id",
            "nisr_id",
            unique=True,
            postgresql_where=text("nisr_id IS NOT NULL"),
        ),
        Index("ix_admin_areas_geom", "geom", postgresql_using="gist"),
        Index("ix_admin_areas_parent", "parent_id"),
        Index("ix_admin_areas_country_level", "country_code", "level"),
    )

    country_code: Mapped[str] = mapped_column(String(2), nullable=False, server_default="RW")
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("admin_areas.id", ondelete="RESTRICT")
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    # Official identifier from the NISR boundary dataset (province 1 digit … village concatenated).
    nisr_id: Mapped[str | None] = mapped_column(String(20))
    name_rw: Mapped[str] = mapped_column(String(120), nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(120), nullable=False)
    centroid = mapped_column(Geography("POINT", srid=4326, spatial_index=False), nullable=True)
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True)
