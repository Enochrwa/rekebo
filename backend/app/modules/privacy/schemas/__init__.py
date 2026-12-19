from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class ExportOut(BaseModel):
    id: UUID
    status: Literal["queued", "ready", "failed", "expired"]
    requested_at: datetime
    ready_at: datetime | None
    expires_at: datetime | None
    size_bytes: int | None


class DeleteIn(BaseModel):
    confirm: Literal["DELETE"]


class DeletionOut(BaseModel):
    status: Literal["none", "pending", "done"]
    scheduled_for: datetime | None
    blockers: list[str]


class RightsOut(BaseModel):
    export: ExportOut | None
    deletion: DeletionOut
