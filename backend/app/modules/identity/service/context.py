from dataclasses import dataclass

from app.core.channels import ChannelRegistry
from app.core.config import Settings
from app.core.field_crypto import FieldCipher
from app.core.security import Hasher, JwtKeyring


@dataclass(frozen=True)
class IdentityContext:
    """Everything identity use-cases need from the composition root (no globals)."""

    settings: Settings
    keyring: JwtKeyring
    hasher: Hasher
    channels: ChannelRegistry
    cipher: FieldCipher | None = None  # protects second-factor secrets (S11-02)
