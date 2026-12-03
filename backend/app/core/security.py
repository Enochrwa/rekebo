"""Cryptographic helpers: Ed25519 JWT keyring, HMAC hashing, opaque token generation.

Nothing here touches the database or any module (core never depends on modules).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.config import Settings

ALGORITHM = "EdDSA"
CLOCK_SKEW_SECONDS = 30


class TokenError(Exception):
    """Access token is malformed, expired, wrongly signed or has an unknown `kid`."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    roles: frozenset[str]
    expires_at: datetime


class JwtKeyring:
    """Signs with the active key; verifies with the active key plus any rotation keys."""

    def __init__(
        self,
        *,
        active_kid: str,
        private_key: Ed25519PrivateKey,
        verify_keys: dict[str, Ed25519PublicKey] | None = None,
        issuer: str,
        audience: str,
    ) -> None:
        self.active_kid = active_kid
        self._private = private_key
        self._public: dict[str, Ed25519PublicKey] = {
            **(verify_keys or {}),
            active_kid: private_key.public_key(),
        }
        self.issuer = issuer
        self.audience = audience

    def issue_access_token(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        roles: frozenset[str],
        ttl_seconds: int,
        now: datetime | None = None,
    ) -> tuple[str, datetime]:
        issued = now or datetime.now(UTC)
        expires = issued + timedelta(seconds=ttl_seconds)
        payload: dict[str, Any] = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": str(user_id),
            "sid": str(session_id),
            "roles": sorted(roles),
            "jti": uuid.uuid4().hex,
            "iat": int(issued.timestamp()),
            "nbf": int(issued.timestamp()),
            "exp": int(expires.timestamp()),
        }
        token = jwt.encode(
            payload, self._private, algorithm=ALGORITHM, headers={"kid": self.active_kid}
        )
        return token, expires

    def verify_access_token(self, token: str, *, now: datetime | None = None) -> AccessClaims:
        current = now or datetime.now(UTC)
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != ALGORITHM:
                raise TokenError("alg")
            key = self._public.get(str(header.get("kid")))
            if key is None:
                raise TokenError("kid")
            claims = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],
                issuer=self.issuer,
                audience=self.audience,
                # Time claims are checked below against the injected clock (testable, one source).
                options={
                    "require": ["exp", "iat", "sub", "sid", "iss", "aud"],
                    "verify_exp": False,
                    "verify_nbf": False,
                    "verify_iat": False,
                },
            )
            if claims["exp"] <= current.timestamp():
                raise TokenError("expired")
            if claims["nbf"] > current.timestamp() + CLOCK_SKEW_SECONDS:
                raise TokenError("invalid")
            return AccessClaims(
                user_id=uuid.UUID(claims["sub"]),
                session_id=uuid.UUID(claims["sid"]),
                roles=frozenset(claims.get("roles", [])),
                expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC),
            )
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise TokenError("invalid") from exc


def _load_private_key(settings: Settings) -> Ed25519PrivateKey:
    pem: bytes | None = None
    if settings.jwt_private_key_pem:
        pem = settings.jwt_private_key_pem.encode()
    elif settings.jwt_private_key_path:
        path = Path(settings.jwt_private_key_path)
        if path.exists():
            pem = path.read_bytes()
        elif settings.is_dev:
            # Stable dev key so tokens survive `fastapi dev` reloads. Never committed (*.pem).
            path.parent.mkdir(parents=True, exist_ok=True)
            key = Ed25519PrivateKey.generate()
            path.write_bytes(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
            path.chmod(0o600)
            return key
    if pem is None:
        if not settings.is_dev:
            raise RuntimeError("No JWT signing key configured")
        return Ed25519PrivateKey.generate()  # ephemeral (tests, first local run)
    loaded = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(loaded, Ed25519PrivateKey):
        raise RuntimeError("JWT signing key must be Ed25519")
    return loaded


def build_keyring(settings: Settings) -> JwtKeyring:
    verify: dict[str, Ed25519PublicKey] = {}
    for kid, pem in settings.jwt_verify_keys.items():
        try:
            public = serialization.load_pem_public_key(pem.encode())
        except ValueError as exc:
            raise RuntimeError(f"verify key {kid} is not a readable PEM public key") from exc
        if not isinstance(public, Ed25519PublicKey):
            raise RuntimeError(f"verify key {kid} must be Ed25519")
        verify[kid] = public
    return JwtKeyring(
        active_kid=settings.jwt_active_kid,
        private_key=_load_private_key(settings),
        verify_keys=verify,
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )


class Hasher:
    """HMAC-SHA256 with a server-side secret: OTP codes, IP addresses, anything low-entropy."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    @classmethod
    def from_settings(cls, settings: Settings) -> Hasher:
        if settings.auth_hmac_key_base64:
            return cls(base64.b64decode(settings.auth_hmac_key_base64))
        if not settings.is_dev:
            raise RuntimeError("AUTH_HMAC_KEY_BASE64 is required")
        return cls(hashlib.sha256(b"rekebo-dev-only-hmac-key").digest())

    def digest(self, *parts: str) -> bytes:
        return hmac.new(self._key, "\x1f".join(parts).encode(), hashlib.sha256).digest()

    def ip_hash(self, ip: str | None) -> str | None:
        return self.digest("ip", ip).hex()[:32] if ip else None


def constant_time_equals(a: bytes, b: bytes) -> bool:
    return hmac.compare_digest(a, b)


REFRESH_PREFIX = "rk1_"


def new_refresh_token() -> str:
    """Opaque 256-bit token. Only its SHA-256 is stored (the token itself is high-entropy)."""
    return REFRESH_PREFIX + secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def new_otp_code(digits: int = 6) -> str:
    return f"{secrets.randbelow(10**digits):0{digits}d}"
