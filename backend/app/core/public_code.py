"""Unguessable public codes (12 chars Crockford base32, 60 bits) for QR codes and links."""

import secrets

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O, U
LENGTH = 12


def new_public_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def normalise_public_code(raw: str) -> str | None:
    """Accept lowercase and the usual look-alikes (I/L→1, O→0); return None if invalid."""
    code = (
        raw.strip().upper().replace("I", "1").replace("L", "1").replace("O", "0").replace("-", "")
    )
    if len(code) != LENGTH or any(c not in ALPHABET for c in code):
        return None
    return code
