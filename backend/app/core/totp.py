"""Time-based one-time passwords (RFC 6238) for staff multi-factor sign-in (S11-02).

Pure functions, no I/O: the secret is a random 160-bit value shown once as base32 (what every
authenticator app understands), codes are 6 digits over HMAC-SHA1 with a 30-second step. SHA-1 is
what Google Authenticator, Authy, Microsoft Authenticator and FreeOTP all use; HMAC-SHA1 is not
affected by the collision attacks on plain SHA-1.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6
SECRET_BYTES = 20  # 160 bits, the RFC 4226 recommendation
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o/1/i/l: read aloud or copied by hand


def new_secret() -> str:
    """Random shared secret, base32 without padding."""
    return base64.b32encode(secrets.token_bytes(SECRET_BYTES)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    cleaned = secret.replace(" ", "").replace("-", "").upper()
    return base64.b32decode(cleaned + "=" * (-len(cleaned) % 8))


def step_at(unix_seconds: float) -> int:
    return int(unix_seconds // STEP_SECONDS)


def code_for_step(secret: str, step: int) -> str:
    mac = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 10**DIGITS:0{DIGITS}d}"


def verify(
    secret: str, code: str, *, now: float, window: int = 1, after_step: int = -1
) -> int | None:
    """The matched step, or None. `window` accepts that many steps either side of now (clock
    drift on cheap phones). `after_step` rejects a code from a step already used, so one code
    cannot be replayed by someone who watched it being typed."""
    digits = code.replace(" ", "").strip()
    if len(digits) != DIGITS or not digits.isdigit():
        return None
    current = step_at(now)
    matched: int | None = None
    for step in range(current - window, current + window + 1):
        # Compare every candidate so timing does not reveal which step was close.
        if hmac.compare_digest(code_for_step(secret, step), digits) and step > after_step:
            matched = step
    return matched


def otpauth_uri(secret: str, *, account: str, issuer: str = "Rekebo") -> str:
    label = f"{quote(issuer)}:{quote(account)}"
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"
    )


def new_recovery_code() -> str:
    """`xxxxx-xxxxx`, 10 characters from a 31-letter alphabet (about 49 bits)."""
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def normalise_recovery_code(value: str) -> str:
    return value.strip().lower().replace(" ", "").replace("_", "-")
