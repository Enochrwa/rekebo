"""Passport public facade (S7-02): append to a chain and prove it has not been altered.

This module is a leaf. It knows nothing about devices, shops or tickets: callers hand it ids and a
ready payload, inside a system RLS context (only the platform writes history).

    hash = SHA-256(prev_hash || canonical_json(event without hash and signature))
    signature = Ed25519(hash)

Truncating the newest events leaves a valid shorter chain, so the owner of the subject also stores
the head (`seq`, `hash`) and passes it to `verify`.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.canonical_json import canonical_json
from app.core.signing import EventSigner
from app.db.uuid7 import uuid7
from app.modules.passport import repo
from app.modules.passport.models import PassportEvent, PassportVerification

GENESIS = bytes(32)
DEVICE = "device"


def _stamp(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def event_digest(event: PassportEvent) -> bytes:
    body = {
        "id": str(event.id),
        "subject_type": event.subject_type,
        "subject_id": str(event.subject_id),
        "seq": event.seq,
        "type": event.type,
        "schema_version": event.schema_version,
        "payload": event.payload,
        "truth_label": event.truth_label,
        "recorded_by_type": event.recorded_by_type,
        "recorded_by_id": str(event.recorded_by_id) if event.recorded_by_id else None,
        "signer_type": event.signer_type,
        "key_id": event.key_id,
        "occurred_at": _stamp(event.occurred_at),
        "recorded_at": _stamp(event.recorded_at),
    }
    return hashlib.sha256(event.prev_hash + canonical_json(body)).digest()


async def append(
    session: AsyncSession,
    signer: EventSigner,
    *,
    subject_id: UUID,
    type: str,
    payload: dict[str, Any],
    truth_label: str,
    recorded_by_type: str,
    recorded_by_id: UUID | None,
    occurred_at: datetime,
    now: datetime,
    subject_type: str = DEVICE,
) -> PassportEvent:
    # One writer per chain, so two events can never claim the same position.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"passport:{subject_type}:{subject_id}"},
    )
    previous = await repo.head(session, subject_type, subject_id)
    event = PassportEvent(
        id=uuid7(),
        subject_type=subject_type,
        subject_id=subject_id,
        seq=previous.seq + 1 if previous else 1,
        type=type,
        schema_version=1,
        payload=payload,
        truth_label=truth_label,
        recorded_by_type=recorded_by_type,
        recorded_by_id=recorded_by_id,
        signer_type="platform_on_behalf",
        prev_hash=previous.hash if previous else GENESIS,
        key_id=signer.key_id,
        occurred_at=occurred_at,
        recorded_at=now,
    )
    event.hash = event_digest(event)
    event.signature = signer.sign(event.hash)
    session.add(event)
    await session.flush()
    return event


async def history(
    session: AsyncSession, subject_id: UUID, *, subject_type: str = DEVICE
) -> list[PassportEvent]:
    return await repo.chain(session, subject_type, subject_id)


async def of_types(
    session: AsyncSession,
    types: tuple[str, ...],
    *,
    subject_ids: list[UUID] | None = None,
    recorded_by: UUID | None = None,
) -> list[PassportEvent]:
    """Device events of some kinds, for derived read models (statistics, reminders)."""
    return await repo.of_types(
        session, DEVICE, types, subject_ids=subject_ids, recorded_by=recorded_by
    )


@dataclass(frozen=True)
class ChainCheck:
    ok: bool
    events: int
    problem: str | None = None  # sequence | link | hash | signature | truncated


def check(
    events: list[PassportEvent],
    signer: EventSigner,
    *,
    head_seq: int,
    head_hash: bytes | None,
) -> ChainCheck:
    previous = GENESIS
    for position, event in enumerate(events, start=1):
        problem = None
        if event.seq != position:
            problem = "sequence"
        elif event.prev_hash != previous:
            problem = "link"
        elif event_digest(event) != event.hash:
            problem = "hash"
        elif not signer.verify(event.hash, event.signature, key_id=event.key_id):
            problem = "signature"
        if problem:
            return ChainCheck(False, len(events), problem)
        previous = event.hash
    if len(events) != head_seq or (head_seq and previous != head_hash):
        return ChainCheck(False, len(events), "truncated")
    return ChainCheck(True, len(events))


async def record_run(
    session: AsyncSession,
    *,
    started_at: datetime,
    finished_at: datetime,
    subjects: int,
    events: int,
    failed: list[dict[str, str]],
) -> PassportVerification:
    run = PassportVerification(
        id=uuid7(),
        started_at=started_at,
        finished_at=finished_at,
        subjects=subjects,
        events=events,
        failures=len(failed),
        failed=failed[:100],
    )
    session.add(run)
    await session.flush()
    return run


async def latest_run(session: AsyncSession) -> PassportVerification | None:
    return await repo.latest_verification(session)
