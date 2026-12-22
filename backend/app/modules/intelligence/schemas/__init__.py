"""API shapes for intelligence and impact. Every claim travels with its `truth_label`."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.truth import TruthLabel

Severity = Literal["watch", "act"]
Overall = Literal["good", "watch", "act"]
ReminderKind = Literal["warranty_expiry", "battery_check"]


class SpecRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=80)


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")
    en: str = Field(min_length=1, max_length=200)
    fr: str = Field(default="", max_length=200)
    rw: str = Field(default="", max_length=200)


class ModelProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["draft", "published"]
    truth_label: Literal["manufacturer", "reported", "estimated"]
    source_note: str | None = Field(default=None, max_length=200)
    release_year: int | None = Field(default=None, ge=1990, le=2100)
    support_until: date | None = None
    specs: list[SpecRow] = Field(default_factory=list, max_length=20)
    strengths: list[Line] = Field(default_factory=list, max_length=8)
    limits: list[Line] = Field(default_factory=list, max_length=8)
    common_issues: list[Line] = Field(default_factory=list, max_length=8)
    care_tips: list[Line] = Field(default_factory=list, max_length=8)


class ModelSummaryOut(BaseModel):
    slug: str
    brand: str
    name: str
    category_id: UUID
    category: str
    release_year: int | None
    truth_label: TruthLabel


class ComponentStat(BaseModel):
    component: str
    devices: int
    truth_label: TruthLabel = "measured"


class RepairStatsOut(BaseModel):
    devices_repaired: int
    components: list[ComponentStat]
    truth_label: TruthLabel = "measured"


class ModelProfileOut(ModelSummaryOut):
    source_note: str | None
    support_until: date | None
    specs: list[SpecRow]
    strengths: list[str]
    limits: list[str]
    common_issues: list[str]
    care_tips: list[str]
    repair_stats: RepairStatsOut | None = None
    updated_at: datetime


class CuratedModelOut(BaseModel):
    """Curation view: every model, with its profile (draft or published) when there is one."""

    model_id: UUID
    category_id: UUID
    category: str
    brand: str
    name: str
    status: Literal["none", "draft", "published"]
    profile: ModelProfileIn | None = None
    slug: str | None = None


class NewModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: UUID
    brand: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)


class QuestionOut(BaseModel):
    id: str
    answers: list[str]


class HealthCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(max_length=20)
    screenshot_media_id: UUID | None = None


class FindingOut(BaseModel):
    code: str
    severity: Severity


class HealthCheckOut(BaseModel):
    id: UUID
    overall: Overall
    findings: list[FindingOut]
    answers: dict[str, str]
    screenshot_url: str | None = None
    created_at: datetime
    truth_label: TruthLabel = "reported"


class ReminderPrefsOut(BaseModel):
    warranty: bool
    battery: bool
    battery_interval_days: int
    warranty_lead_days: int


class ReminderPrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warranty: bool | None = None
    battery: bool | None = None
    battery_interval_days: int | None = Field(default=None, ge=30, le=365)
    warranty_lead_days: int | None = Field(default=None, ge=1, le=60)


class ReminderOut(BaseModel):
    id: UUID
    device_id: UUID
    device: str
    kind: ReminderKind
    due_at: datetime
    expires_on: date | None
    status: Literal["scheduled", "sent"]


class ImpactOut(BaseModel):
    """An estimate, never a measurement. `devices`/`grams` are null below the privacy floor."""

    devices: int | None
    grams: int | None
    method_version: str
    truth_label: TruthLabel = "estimated"
