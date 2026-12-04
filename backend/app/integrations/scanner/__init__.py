from app.core.scanner import ScanResult


class NoopScanner:
    """Marks everything clean. Placeholder until the ClamAV adapter ships — see S2 report."""

    async def scan(self, data: bytes) -> ScanResult:
        return ScanResult(clean=True)


class FlaggingScanner:
    """Test double: reports anything containing the EICAR marker as infected."""

    async def scan(self, data: bytes) -> ScanResult:
        if b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in data:
            return ScanResult(clean=False, signature="Eicar-Test-Signature")
        return ScanResult(clean=True)
