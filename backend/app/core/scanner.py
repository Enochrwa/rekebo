"""Malware-scan port. Images are re-encoded (which already destroys embedded payloads), but the
security doc requires an AV hook: ClamAV is wired in when the daemon is deployed (Sprint 11)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ScanResult:
    clean: bool
    signature: str | None = None


class MalwareScanner(Protocol):
    async def scan(self, data: bytes) -> ScanResult: ...
