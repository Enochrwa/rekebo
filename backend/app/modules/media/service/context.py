from dataclasses import dataclass

from app.core.config import Settings
from app.core.scanner import MalwareScanner
from app.core.storage import ObjectStorage


@dataclass(frozen=True)
class MediaContext:
    settings: Settings
    storage: ObjectStorage
    scanner: MalwareScanner
