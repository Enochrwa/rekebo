"""The sandbox adapter and the settings that keep it out of production."""

import json
from datetime import timedelta

import pytest
from app.core import clock
from app.core.config import Settings
from app.core.payments import BadEvent, BadSignature, CollectionRequest, PaymentProvider
from app.integrations.payments import SandboxProvider, build_payment_provider
from app.integrations.payments.sandbox import SIGNATURE_HEADER

PROVIDER = SandboxProvider(secret="s" * 32, fee_bps=250)


def _ask(phone: str) -> CollectionRequest:
    return CollectionRequest(
        reference="PAY-ABC", amount=5000, currency="RWF", phone=phone, description="x"
    )


@pytest.mark.parametrize(
    ("tail", "state", "failure"),
    [
        ("1234", "succeeded", None),
        ("0001", "failed", "insufficient_funds"),
        ("0002", "failed", "declined"),
        ("0003", "pending", None),
    ],
)
async def test_outcome_follows_the_number(tail: str, state: str, failure: str | None) -> None:
    assert isinstance(PROVIDER, PaymentProvider)
    result = await PROVIDER.collect(_ask(f"+25078812{tail}"))
    assert result.accepted
    status = await PROVIDER.status(reference="PAY-ABC", provider_ref=result.provider_ref)
    assert (status.state, status.failure_code) == (state, failure)
    if state == "succeeded":
        assert (status.amount, status.currency, status.fee) == (5000, "RWF", 125)


async def test_a_refused_or_unknown_attempt() -> None:
    assert not (await PROVIDER.collect(_ask("+250788120004"))).accepted
    status = await PROVIDER.status(reference="PAY-ABC", provider_ref=None)
    assert status.state == "pending"  # silence is never a failure
    assert "788" not in repr(_ask("+250788123456"))  # a payer's number never reaches a log


def test_callbacks_need_a_fresh_correct_signature() -> None:
    body = json.dumps(
        {
            "event_id": "e1",
            "reference": "PAY-ABC",
            "status": "succeeded",
            "amount": 5000,
            "currency": "RWF",
            "fee": 50,
        }
    ).encode()
    event = PROVIDER.parse_event({SIGNATURE_HEADER: PROVIDER.sign(body)}, body)
    assert (event.event_id, event.status.amount, event.status.fee) == ("e1", 5000, 50)
    old = int((clock.utcnow() - timedelta(minutes=6)).timestamp())
    for header in (
        "",
        "t=abc,v1=00",
        PROVIDER.sign(body, at=old),
        PROVIDER.sign(body + b" "),
        SandboxProvider(secret="t" * 32).sign(body),
    ):
        with pytest.raises(BadSignature):
            PROVIDER.parse_event({SIGNATURE_HEADER: header}, body)


@pytest.mark.parametrize(
    "payload",
    [
        b"nonsense",
        b"[]",
        b'{"event_id":"e","reference":"r","status":"paid"}',
        b'{"event_id":"e","reference":"r","status":"succeeded","amount":-1,"currency":"RWF"}',
        b'{"event_id":"e","reference":"r","status":"succeeded","amount":1.5,"currency":"RWF"}',
    ],
)
def test_malformed_callbacks_are_refused(payload: bytes) -> None:
    with pytest.raises(BadEvent):
        PROVIDER.parse_event({SIGNATURE_HEADER: PROVIDER.sign(payload)}, payload)


def test_the_sandbox_never_runs_in_production() -> None:
    assert build_payment_provider(Settings(app_env="test")) is None
    with pytest.raises(ValueError, match="PSP_WEBHOOK_SECRET"):
        Settings(app_env="staging", psp_provider="sandbox")
    with pytest.raises(ValueError, match="moves no money"):
        Settings(app_env="production", psp_provider="sandbox", psp_webhook_secret="s" * 32)
