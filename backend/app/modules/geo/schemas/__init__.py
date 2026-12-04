from uuid import UUID

from pydantic import BaseModel


class AdminAreaOut(BaseModel):
    id: UUID
    code: str
    level: str
    parent_id: UUID | None
    name: str
