from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AuditEntryOut(BaseModel):
    id: UUID
    at: datetime
    action: str
    entity_type: str
    entity_id: UUID | None
    actor_user_id: UUID | None
    actor_type: str
    meta: dict[str, object]


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    next_cursor: str | None = None


Role = Literal["admin", "moderator", "agent"]


class RoleGrantIn(BaseModel):
    phone: str = Field(min_length=8, max_length=32, description="The phone they sign in with")
    role: Role


class RoleRevokeIn(BaseModel):
    user_id: UUID
    role: Role


class RoleGrantedOut(BaseModel):
    user_id: UUID
    role: Role
    changed: bool


class RoleHolderOut(BaseModel):
    user_id: UUID
    role: str
    phone_masked: str | None = None


class StatsOut(BaseModel):
    businesses_total: int
    businesses_by_tier: dict[str, int]
    verification_queue: int
    qa_pending: int
    items_live: int
    kits_available: int
    kits_assigned: int


class ModerationIn(BaseModel):
    status: Literal["active", "suspended", "closed"]
    reason: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9_]+$")
