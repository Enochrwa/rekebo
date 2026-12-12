import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from app.core.client_ip import client_ip
from app.core.config import Settings
from app.core.errors import AppError
from app.core.pagination import clamp_limit, decode_cursor, encode_cursor
from app.core.phone import mask_phone, normalise_phone
from app.core.security import (
    Hasher,
    JwtKeyring,
    TokenError,
    build_keyring,
    hash_refresh_token,
    new_otp_code,
    new_refresh_token,
)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from starlette.requests import Request


def _keyring(kid: str = "k1", key: Ed25519PrivateKey | None = None, **kw) -> JwtKeyring:  # type: ignore[no-untyped-def]
    return JwtKeyring(
        active_kid=kid,
        private_key=key or Ed25519PrivateKey.generate(),
        issuer="rekebo",
        audience="rekebo-api",
        **kw,
    )


def _issue(k: JwtKeyring, **kw) -> str:  # type: ignore[no-untyped-def]
    token, _ = k.issue_access_token(
        user_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        roles=frozenset({"agent"}),
        ttl_seconds=60,
        **kw,
    )
    return token


def test_jwt_roundtrip_and_claims() -> None:
    k = _keyring()
    uid, sid = uuid.uuid4(), uuid.uuid4()
    token, exp = k.issue_access_token(
        user_id=uid, session_id=sid, roles=frozenset({"admin"}), ttl_seconds=900
    )
    claims = k.verify_access_token(token)
    assert (claims.user_id, claims.session_id, claims.roles) == (uid, sid, frozenset({"admin"}))
    assert abs((exp - datetime.now(UTC)).total_seconds() - 900) < 5
    assert jwt.get_unverified_header(token) == {"alg": "EdDSA", "typ": "JWT", "kid": "k1"}


def test_jwt_rejects_expired_tampered_foreign_and_alg_confusion() -> None:
    k = _keyring()
    old = _issue(k, now=datetime.now(UTC) - timedelta(hours=1))
    with pytest.raises(TokenError, match="expired"):
        k.verify_access_token(old)
    good = _issue(k)
    head, payload, sig = good.split(".")
    with pytest.raises(TokenError):
        # flip a character in the middle: the final base64 char carries padding bits, so altering
        # only the tail is sometimes a no-op (this made the test flaky ~1 run in 100)
        k.verify_access_token(
            f"{head}.{payload}.{sig[:10]}{'A' if sig[10] != 'A' else 'B'}{sig[11:]}"
        )
    with pytest.raises(TokenError):  # signed by a different key under the same kid
        k.verify_access_token(_issue(_keyring()))
    with pytest.raises(TokenError):  # alg=none / HS256 confusion
        k.verify_access_token(jwt.encode({"sub": "x"}, "s" * 40, algorithm="HS256"))
    other_aud = JwtKeyring(
        active_kid="k1", private_key=Ed25519PrivateKey.generate(), issuer="rekebo", audience="x"
    )
    with pytest.raises(TokenError):
        k.verify_access_token(_issue(other_aud))


def test_key_rotation_keeps_old_tokens_valid_until_removed() -> None:
    old_key = Ed25519PrivateKey.generate()
    old = _keyring("k1", old_key)
    token = _issue(old)
    rotated = _keyring("k2", verify_keys={"k1": old_key.public_key()})
    assert rotated.verify_access_token(token).roles == frozenset({"agent"})
    assert jwt.get_unverified_header(_issue(rotated))["kid"] == "k2"
    retired = _keyring("k2")
    with pytest.raises(TokenError, match="kid"):
        retired.verify_access_token(token)


def test_production_refuses_to_boot_with_dev_defaults() -> None:
    with pytest.raises(ValueError, match="OTP_CHANNEL=console"):
        Settings(app_env="production")
    with pytest.raises(ValueError, match="OTP_DEV_FIXED_CODE"):
        Settings(app_env="staging", otp_dev_fixed_code="123456", otp_channel="sms")
    with pytest.raises(ValueError, match="AUTH_HMAC_KEY"):
        Settings(app_env="staging", otp_channel="sms")
    with pytest.raises(RuntimeError):
        build_keyring(Settings(app_env="test", jwt_verify_keys={"a": "junk"}))  # bad PEM


def test_dev_key_file_is_generated_once(tmp_path: Path) -> None:
    path = tmp_path / "secrets" / "k.pem"
    s = Settings(app_env="local", jwt_private_key_path=str(path))
    t = _issue(build_keyring(s))
    assert path.exists() and oct(path.stat().st_mode)[-3:] == "600"
    assert build_keyring(s).verify_access_token(t)  # same key after a "restart"


def test_hasher_is_keyed_and_domain_separated() -> None:
    a, b = Hasher(b"a" * 32), Hasher(b"b" * 32)
    assert a.digest("otp", "1") == a.digest("otp", "1") != b.digest("otp", "1")
    assert a.digest("ab", "c") != a.digest("a", "bc")
    assert a.ip_hash(None) is None and len(a.ip_hash("1.2.3.4") or "") == 32


def test_token_helpers() -> None:
    t = new_refresh_token()
    assert (
        t.startswith("rk1_")
        and len(t) > 40
        and hash_refresh_token(t) != hash_refresh_token(t + "x")
    )
    codes = {new_otp_code() for _ in range(200)}
    assert all(len(c) == 6 and c.isdigit() for c in codes) and len(codes) > 150


FIXTURE = Path(__file__).resolve().parents[3] / "packages/validators/fixtures/phone-cases.json"


@pytest.mark.skipif(not FIXTURE.exists(), reason="shared fixture added with the validators package")
def test_phone_matches_shared_fixture() -> None:
    for case in json.loads(FIXTURE.read_text()):
        assert normalise_phone(case["input"]) == case["e164"], case["input"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0788123456", "+250788123456"),
        ("0788 123 456", "+250788123456"),
        ("+250 788 123 456", "+250788123456"),
        ("250788123456", "+250788123456"),
        ("0722123456", "+250722123456"),
        ("+254712345678", "+254712345678"),
        ("12345", None),
        ("", None),
        ("abc", None),
        ("0188123456", None),
        ("+2507881234567890123456789012345678", None),
    ],
)
def test_phone_normalisation(raw: str, expected: str | None) -> None:
    assert normalise_phone(raw) == expected


def test_mask_phone() -> None:
    assert mask_phone("+250788123456") == "+250••••••456"


def _req(client: tuple[str, int] | None, xff: str | None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": client})


def test_client_ip_trust_model() -> None:
    assert client_ip(_req(("9.9.9.9", 1), "1.1.1.1"), 0) == "9.9.9.9"
    assert client_ip(_req(("10.0.0.1", 1), "6.6.6.6, 1.1.1.1"), 1) == "1.1.1.1"  # spoof ignored
    assert client_ip(_req(("10.0.0.1", 1), "6.6.6.6, 1.1.1.1, 10.0.0.2"), 2) == "1.1.1.1"
    assert client_ip(_req(("10.0.0.1", 1), None), 1) == "10.0.0.1"
    assert client_ip(_req(None, None), 0) is None


def test_cursor_roundtrip_and_tamper() -> None:
    c = encode_cursor({"id": "abc", "n": 3})
    assert decode_cursor(c) == {"id": "abc", "n": 3} and decode_cursor(None) is None
    for bad in ("!!!", encode_cursor({"a": 1})[:-3] + "zzzz", "W10"):
        with pytest.raises(AppError):
            decode_cursor(bad)
    assert (clamp_limit(None), clamp_limit(0), clamp_limit(10_000)) == (20, 1, 100)
