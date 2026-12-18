"""Canonical JSON, field encryption, identifier rules and chain checking: no database."""

import os
from datetime import UTC, datetime

import pytest
from app.core.canonical_json import canonical_json
from app.core.field_crypto import FieldCipher
from app.core.signing import EventSigner
from app.modules.devices.service import pure
from app.modules.passport import service as passport
from app.modules.passport.models import PassportEvent
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def test_canonical_json_is_stable_and_orders_by_utf16() -> None:
    assert (
        canonical_json({"b": 1, "a": [True, None, "é\n"]})
        == '{"a":[true,null,"é\\n"],"b":1}'.encode()
    )
    # U+10000 sorts before U+E000 in UTF-16 (surrogates), after it by code point.
    assert canonical_json({"\ue000": 1, "\U00010000": 2}).index(
        "\U00010000".encode()
    ) < canonical_json({"\ue000": 1, "\U00010000": 2}).index("\ue000".encode())
    for bad in (1.5, 2**60, {1: 2}):
        with pytest.raises((TypeError, ValueError)):
            canonical_json(bad)


def test_field_encryption_is_bound_to_its_record_and_rotates() -> None:
    old, new, pepper = os.urandom(32), os.urandom(32), os.urandom(32)
    first = FieldCipher(key_id="k1", keks={"k1": old}, pepper=pepper)
    blob = first.encrypt("356938035643809", context="imei:a")
    assert b"356938035643809" not in blob
    assert blob != first.encrypt("356938035643809", context="imei:a")
    rotated = FieldCipher(key_id="k2", keks={"k1": old, "k2": new}, pepper=pepper)
    assert rotated.decrypt(blob, key_id="k1", context="imei:a") == "356938035643809"
    with pytest.raises(InvalidTag):
        rotated.decrypt(blob, key_id="k1", context="imei:b")
    assert first.blind_index("imei", "1") == rotated.blind_index("imei", "1")
    assert first.blind_index("imei", "1") != first.blind_index("serial", "1")


def test_identifier_rules() -> None:
    assert pure.clean_imei("35-693803-564380-9") == "356938035643809"
    assert pure.clean_imei("356938035643808") is None
    assert pure.clean_imei("12345") is None
    assert pure.clean_serial(" c02x-l0 abc ") == "C02XL0ABC"
    assert pure.clean_serial("ab") is None


def _chain(signer: EventSigner, n: int) -> list[PassportEvent]:
    events: list[PassportEvent] = []
    now = datetime(2027, 3, 1, tzinfo=UTC)
    for i in range(1, n + 1):
        e = PassportEvent(
            id=__import__("uuid").uuid4(),
            subject_type="device",
            subject_id=__import__("uuid").UUID(int=1),
            seq=i,
            type="assessed",
            schema_version=1,
            payload={"battery_health_pct": 80 + i},
            truth_label="reported",
            recorded_by_type="user",
            recorded_by_id=None,
            signer_type="platform_on_behalf",
            prev_hash=events[-1].hash if events else passport.GENESIS,
            key_id=signer.key_id,
            occurred_at=now,
            recorded_at=now,
        )
        e.hash = passport.event_digest(e)
        e.signature = signer.sign(e.hash)
        events.append(e)
    return events


def test_chain_check_finds_every_kind_of_tampering() -> None:
    signer = EventSigner(key_id="t", private_key=Ed25519PrivateKey.generate())
    events = _chain(signer, 3)
    head = events[-1].hash
    assert passport.check(events, signer, head_seq=3, head_hash=head).ok

    assert passport.check(events[:2], signer, head_seq=3, head_hash=head).problem == "truncated"
    assert passport.check(events[1:], signer, head_seq=3, head_hash=head).problem == "sequence"
    events[1].payload = {"battery_health_pct": 100}
    assert passport.check(events, signer, head_seq=3, head_hash=head).problem == "hash"
    events[1].hash = passport.event_digest(events[1])  # recomputed without the key
    assert passport.check(events, signer, head_seq=3, head_hash=head).problem == "signature"
    events[1].signature = signer.sign(events[1].hash)  # even with it, the next link breaks
    assert passport.check(events, signer, head_seq=3, head_hash=head).problem == "link"
