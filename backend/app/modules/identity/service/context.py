from dataclasses import dataclass

from app.core.channels import ChannelRegistry
from app.core.config import Settings
from app.core.security import Hasher, JwtKeyring


@dataclass(frozen=True)
class IdentityContext:
    """Everything identity use-cases need from the composition root (no globals)."""

    settings: Settings
    keyring: JwtKeyring
    hasher: Hasher
    channels: ChannelRegistry
