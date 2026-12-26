"""A stand-in provider for development, demos and tests. It moves no money and is refused in
production (see `Settings`).

It keeps no state, so the API and the worker agree without sharing memory: the outcome is chosen
by the last four digits of the payer's number and written into the provider reference.

    ...0001  the payer has not enough money     -> failed (insufficient_funds)
    ...0002  the payer refuses the prompt       -> failed (declined)
    ...0003  the payer never answers            -> stays pending until it expires
    ...0004  the provider refuses the request   -> not accepted
    ...0005  a release TO this number is refused (the shop's payout number)
    ...0006  the payer approves, but the money cannot be sent back automatically
    others   the payer approves                 -> succeeded on the first status check

Callbacks are signed like a real provider's: `X-Sandbox-Signature: t=<unix>,v1=<hex>`, an
HMAC-SHA256 of `"<t>." + body`, accepted for five minutes.
"""

import hashlib
import hmac
import json
from collections.abc import Mapping

from app.core import clock
from app.core.payments import (
    FAILURE_CODES,
    BadEvent,
    BadSignature,
    CollectionRequest,
    CollectionResult,
    ProviderEvent,
    ProviderStatus,
    TransferRequest,
)

SIGNATURE_HEADER = "x-sandbox-signature"
TOLERANCE_SECONDS = 300
_OUTCOMES = {"0001": "nofunds", "0002": "declined", "0003": "wait", "0006": "noreturn"}
_STATES = ("pending", "succeeded", "failed")


def _int(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 10**12:
        raise BadEvent("amount")
    return value


class SandboxProvider:
    name = "sandbox"

    def __init__(self, *, secret: str, fee_bps: int = 100) -> None:
        self._secret = secret.encode()
        self._fee_bps = fee_bps

    def _fee(self, amount: int) -> int:
        return amount * self._fee_bps // 10_000

    async def collect(self, request: CollectionRequest) -> CollectionResult:
        tail = request.phone[-4:]
        if tail == "0004":
            return CollectionResult(accepted=False, failure_code="other")
        outcome = _OUTCOMES.get(tail, "ok")
        ref = f"sbx_{outcome}_{request.amount}_{request.currency}_{request.reference}"
        return CollectionResult(accepted=True, provider_ref=ref)

    async def transfer(self, request: TransferRequest) -> CollectionResult:
        if request.kind == "release" and (request.phone or "").endswith("0005"):
            return CollectionResult(accepted=False, failure_code="unreachable")
        if request.kind == "refund" and request.collection_ref.startswith("sbx_noreturn_"):
            return CollectionResult(accepted=False, failure_code="other")
        if not 0 <= request.commission <= request.amount:
            return CollectionResult(accepted=False, failure_code="other")
        ref = f"sbx_out_{request.amount}_{request.currency}_{request.reference}"
        return CollectionResult(accepted=True, provider_ref=ref)

    async def status(self, *, reference: str, provider_ref: str | None) -> ProviderStatus:
        parts = (provider_ref or "").split("_", 4)
        if len(parts) != 5 or parts[0] != "sbx" or parts[4] != reference:
            return ProviderStatus(state="pending")  # never reached us: unknown
        outcome, amount, currency = parts[1], int(parts[2]), parts[3]
        if outcome == "out":  # a release or refund: no fee
            return ProviderStatus(state="succeeded", amount=amount, currency=currency)
        if outcome in ("ok", "noreturn"):
            return ProviderStatus(
                state="succeeded", amount=amount, currency=currency, fee=self._fee(amount)
            )
        if outcome == "nofunds":
            return ProviderStatus(state="failed", failure_code="insufficient_funds")
        if outcome == "declined":
            return ProviderStatus(state="failed", failure_code="declined")
        return ProviderStatus(state="pending")

    def sign(self, body: bytes, *, at: int | None = None) -> str:
        t = int(clock.utcnow().timestamp()) if at is None else at
        digest = hmac.new(self._secret, f"{t}.".encode() + body, hashlib.sha256).hexdigest()
        return f"t={t},v1={digest}"

    def parse_event(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent:
        lowered = {k.lower(): v for k, v in headers.items()}
        given = lowered.get(SIGNATURE_HEADER, "")
        parts = dict(p.split("=", 1) for p in given.split(",") if "=" in p)
        stamp = parts.get("t", "")
        if not stamp.isascii() or not stamp.isdigit() or len(stamp) > 12:
            raise BadSignature
        if abs(int(clock.utcnow().timestamp()) - int(stamp)) > TOLERANCE_SECONDS:
            raise BadSignature
        if not hmac.compare_digest(given.encode(), self.sign(body, at=int(stamp)).encode()):
            raise BadSignature
        try:
            data = json.loads(body)
            state = data["status"]
            event_id, reference = str(data["event_id"]), str(data["reference"])
            if state not in _STATES or not (0 < len(event_id) <= 100 and 0 < len(reference) <= 40):
                raise BadEvent("fields")
            amount = currency = None
            fee = 0
            if state == "succeeded":
                amount, currency = _int(data["amount"]), str(data["currency"])[:3]
                fee = _int(data.get("fee", 0))
            failure = None
            if state == "failed":
                failure = str(data.get("failure_code", "other"))
                failure = failure if failure in FAILURE_CODES else "other"
            provider_ref = data.get("provider_ref")
            return ProviderEvent(
                event_id=event_id,
                reference=reference,
                provider_ref=None if provider_ref is None else str(provider_ref)[:80],
                status=ProviderStatus(
                    state=state, amount=amount, currency=currency, fee=fee, failure_code=failure
                ),
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise BadEvent("body") from exc
