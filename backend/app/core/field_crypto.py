"""Field-level encryption for IMEI and serial numbers (data-model §5).

Envelope encryption: each value gets its own AES-256-GCM data key, wrapped by a key-encryption key
(KEK) from the secret store. `key_id` is stored beside the ciphertext so the KEK can rotate. A
keyed blind index allows exact-match lookups without decrypting. Neither key is in the database.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings

_VERSION = b"v1"
_NONCE = 12
_WRAPPED = 32 + 16  # data key + GCM tag


class FieldCipher:
    def __init__(self, *, key_id: str, keks: dict[str, bytes], pepper: bytes) -> None:
        if key_id not in keks or any(len(k) != 32 for k in keks.values()):
            raise RuntimeError("Field encryption keys must be 32 bytes and include the active one")
        if len(pepper) < 32:
            raise RuntimeError("Blind index pepper must be at least 32 bytes")
        self.key_id = key_id
        self._keks = keks
        self._pepper = pepper

    @classmethod
    def from_settings(cls, settings: Settings) -> FieldCipher:
        def dev(label: str) -> bytes:
            if not settings.is_dev:
                raise RuntimeError("Field encryption keys are required")
            return hashlib.sha256(f"rekebo-dev-only-{label}".encode()).digest()

        kek = (
            base64.b64decode(settings.field_encryption_kek_base64)
            if settings.field_encryption_kek_base64
            else dev("kek")
        )
        pepper = (
            base64.b64decode(settings.blind_index_pepper_base64)
            if settings.blind_index_pepper_base64
            else dev("pepper")
        )
        keks = {k: base64.b64decode(v) for k, v in settings.field_retired_keks.items()}
        keks[settings.field_encryption_key_id] = kek
        return cls(key_id=settings.field_encryption_key_id, keks=keks, pepper=pepper)

    def encrypt(self, value: str, *, context: str) -> bytes:
        """`context` (field name + record id) is authenticated, so a ciphertext copied onto
        another row does not decrypt."""
        aad = context.encode()
        data_key = os.urandom(32)
        wrap_nonce, nonce = os.urandom(_NONCE), os.urandom(_NONCE)
        wrapped = AESGCM(self._keks[self.key_id]).encrypt(wrap_nonce, data_key, aad)
        body = AESGCM(data_key).encrypt(nonce, value.encode(), aad)
        return _VERSION + wrap_nonce + wrapped + nonce + body

    def decrypt(self, blob: bytes, *, key_id: str, context: str) -> str:
        if blob[:2] != _VERSION:
            raise ValueError("unknown ciphertext version")
        aad = context.encode()
        at = 2
        wrap_nonce, at = blob[at : at + _NONCE], at + _NONCE
        wrapped, at = blob[at : at + _WRAPPED], at + _WRAPPED
        nonce, at = blob[at : at + _NONCE], at + _NONCE
        data_key = AESGCM(self._keks[key_id]).decrypt(wrap_nonce, wrapped, aad)
        return AESGCM(data_key).decrypt(nonce, blob[at:], aad).decode()

    def blind_index(self, kind: str, value: str) -> bytes:
        return hmac.new(self._pepper, f"{kind}:{value}".encode(), hashlib.sha256).digest()
