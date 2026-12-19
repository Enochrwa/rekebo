from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Kind = Literal["certificate", "training", "apprenticeship", "award"]
TruthLabel = Literal["reported", "inspected", "measured"]


class ProfileIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)
    headline: str | None = Field(default=None, max_length=120)
    bio: str | None = Field(default=None, max_length=600)
    skill_category_ids: list[UUID] = Field(default_factory=list, max_length=12)
    languages: list[Literal["rw", "en", "fr", "sw"]] = Field(default_factory=list, max_length=4)
    started_year: int | None = Field(default=None, ge=1970, le=2100)
    visibility: Literal["hidden", "public"] = "hidden"
    show_shops: bool = False


class CredentialIn(BaseModel):
    kind: Kind
    title: str = Field(min_length=2, max_length=120)
    issuer: str | None = Field(default=None, max_length=120)
    year: int | None = Field(default=None, ge=1970, le=2100)


class CredentialOut(BaseModel):
    id: UUID
    kind: Kind
    title: str
    issuer: str | None
    year: int | None
    status: Literal["reported", "verified", "rejected"]
    truth_label: TruthLabel
    review_note: str | None


class ProfileOut(BaseModel):
    id: UUID
    public_code: str
    public_url: str
    display_name: str
    headline: str | None
    bio: str | None
    skill_category_ids: list[UUID]
    languages: list[str]
    started_year: int | None
    visibility: Literal["hidden", "public"]
    show_shops: bool
    credentials: list[CredentialOut]


class CategoryCount(BaseModel):
    category: str
    count: int


class ShopMini(BaseModel):
    name: str
    slug: str


class EndorsementOut(BaseModel):
    shop: ShopMini
    since: datetime


class JobsOut(BaseModel):
    total: int
    confirmed: int
    since_month: str | None
    shops: int
    on_time_percent: int | None
    by_category: list[CategoryCount]
    truth_label: TruthLabel


class RatingOut(BaseModel):
    average: float
    count: int


class PublicTechnicianOut(BaseModel):
    public_code: str
    display_name: str
    headline: str | None
    bio: str | None
    languages: list[str]
    started_year: int | None
    skills: list[str]
    jobs: JobsOut
    rating: RatingOut | None
    credentials: list[CredentialOut]
    endorsements: list[EndorsementOut]
    shops: list[ShopMini]


class MyPassportOut(BaseModel):
    profile: ProfileOut | None
    preview: PublicTechnicianOut | None


class ReviewCredentialIn(BaseModel):
    verdict: Literal["verify", "reject"]
    note: str | None = Field(default=None, max_length=200)


class QueueItemOut(BaseModel):
    credential: CredentialOut
    technician_code: str
    technician_name: str
    created_at: datetime


class QueueOut(BaseModel):
    items: list[QueueItemOut]


class EndorseIn(BaseModel):
    code: str = Field(min_length=8, max_length=24)


class TeamEndorsementOut(BaseModel):
    id: UUID
    technician_code: str
    technician_name: str
    created_at: datetime
