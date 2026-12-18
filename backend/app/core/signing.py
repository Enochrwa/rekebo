"""Platform signature over Passport event hashes (`signer_type = platform_on_behalf`)."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.config import Settings


class EventSigner:
    def __init__(
        self,
        *,
        key_id: str,
        private_key: Ed25519PrivateKey,
        retired: dict[str, Ed25519PublicKey] | None = None,
    ) -> None:
        self.key_id = key_id
        self._private = private_key
        self._public = {**(retired or {}), key_id: private_key.public_key()}

    def sign(self, digest: bytes) -> bytes:
        return self._private.sign(digest)

    def verify(self, digest: bytes, signature: bytes, *, key_id: str) -> bool:
        key = self._public.get(key_id)
        if key is None:
            return False
        try:
            key.verify(signature, digest)
        except InvalidSignature:
            return False
        return True

    def public_keys(self) -> dict[str, str]:
        """`{key_id: base64 raw Ed25519 public key}`, so anyone can check a signature."""
        return {
            kid: base64.b64encode(
                key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            ).decode()
            for kid, key in self._public.items()
        }

    @classmethod
    def from_settings(cls, settings: Settings) -> EventSigner:
        pem: bytes | None = None
        if settings.passport_signing_key_pem:
            pem = settings.passport_signing_key_pem.encode()
        elif settings.passport_signing_key_path:
            pem = Path(settings.passport_signing_key_path).read_bytes()
        if pem is None:
            if not settings.is_dev:
                raise RuntimeError("No Passport signing key configured")
            # Stable in dev and test: history signed before a restart still verifies.
            seed = hashlib.sha256(b"rekebo-dev-only-passport-key").digest()
            private = Ed25519PrivateKey.from_private_bytes(seed)
        else:
            loaded = serialization.load_pem_private_key(pem, password=None)
            if not isinstance(loaded, Ed25519PrivateKey):
                raise RuntimeError("Passport signing key must be Ed25519")
            private = loaded
        retired: dict[str, Ed25519PublicKey] = {}
        for kid, text in settings.passport_verify_keys.items():
            public = serialization.load_pem_public_key(text.encode())
            if not isinstance(public, Ed25519PublicKey):
                raise RuntimeError(f"Passport verify key {kid} must be Ed25519")
            retired[kid] = public
        return cls(key_id=settings.passport_key_id, private_key=private, retired=retired)
