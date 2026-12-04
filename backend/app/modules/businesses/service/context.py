from dataclasses import dataclass

from app.core.config import Settings
from app.modules.media.service import MediaContext


@dataclass(frozen=True)
class BusinessContext:
    settings: Settings
    media: MediaContext
