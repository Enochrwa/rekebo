from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel


class CategoryOut(BaseModel):
    id: UUID
    slug: str
    kind: str
    name: str
    children: list[CategoryOut] = []
