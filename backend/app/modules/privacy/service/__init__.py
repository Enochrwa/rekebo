"""Data-subject rights (S8-05): access/portability (export) and erasure.

Export: one JSON bundle of everything held *about the person*, assembled from the tables that
carry their id or their customer reference. Secrets and hashes are never part of it.

Erasure: a request starts a 14-day grace period. At the end a worker removes the identity
(name, phone, email, sessions, preferences, free text, photos, memberships, technician profile) and
closes the person's devices. What the law obliges the platform to keep for the other party or for
tax and warranty purposes stays, without an identity attached: repair tickets, the signed quote
snapshots, review ratings, the audit trail, and the consent ledger. Those rows keep an opaque user
reference that no longer points at anyone.
"""

import json
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.core.security import Hasher
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.modules.privacy.models import DataExport, DeletionRequest

EXPORT_REQUESTED = "privacy.export_requested"
EXPORT_TTL = timedelta(days=7)
EXPORT_COOLDOWN = timedelta(hours=24)
GRACE = timedelta(days=14)
OPEN_TICKET = "('collected', 'cancelled')"
OPEN_DISPUTE = "('open', 'in_mediation', 'proposed')"
SECRET_PARTS = ("hash", "token", "secret", "salt", "nonce", "ciphertext", "blind_idx", "key_id")

# (name, FROM ... WHERE, parameters used). Each row is exported as JSON minus secret-looking keys.
EXPORT_SPEC: tuple[tuple[str, str], ...] = (
    ("account", "users t WHERE t.id = :u"),
    ("identifiers", "user_identifiers t WHERE t.user_id = :u"),
    ("consents", "consents t WHERE t.subject_user_id = :u"),
    ("sessions", "sessions t WHERE t.user_id = :u"),
    ("notification_preferences", "notification_prefs t WHERE t.user_id = :u"),
    ("notifications", "notifications t WHERE t.user_id = :u"),
    ("message_log", "notification_log t WHERE t.user_id = :u"),
    ("shop_memberships", "memberships t WHERE t.user_id = :u"),
    ("repair_requests", "requests t WHERE t.requester_user_id = :u OR t.customer_ref = :r"),
    ("quotes_received", "quotes t WHERE t.customer_ref = :r AND t.status <> 'draft'"),
    ("repairs", "tickets t WHERE t.customer_ref = :r"),
    ("reviews", "reviews t WHERE t.customer_ref = :r"),
    ("deposits", "deposits t WHERE t.customer_ref = :r"),
    (
        "deposit_payments",
        "money_transfers t JOIN deposits d ON d.id = t.deposit_id WHERE d.customer_ref = :r",
    ),
    ("conversations", "conversations t WHERE t.customer_ref = :r"),
    (
        "messages",
        "conversation_messages t JOIN conversations c ON c.id = t.conversation_id "
        "WHERE c.customer_ref = :r AND t.hidden_at IS NULL",
    ),
    ("devices_owned", "device_ownerships t WHERE t.owner_ref = :r"),
    ("device_notes", "device_notes t WHERE t.owner_ref = :r"),
    ("device_repairs", "device_repairs t WHERE t.owner_ref = :r"),
    ("device_transfers", "device_transfers t WHERE t.owner_ref = :r"),
    ("device_shares", "share_grants t WHERE t.owner_ref = :r"),
    ("device_health_checks", "health_checks t WHERE t.owner_ref = :r"),
    ("reminder_settings", "reminder_prefs t WHERE t.user_id = :u"),
    ("reminders", "reminders t WHERE t.user_id = :u"),
    ("technician_profile", "technician_profiles t WHERE t.user_id = :u"),
    (
        "technician_credentials",
        "technician_credentials t JOIN technician_profiles p ON p.id = t.profile_id "
        "WHERE p.user_id = :u",
    ),
    ("disputes", "disputes t WHERE t.customer_ref = :r"),
    (
        "dispute_case_file",
        "dispute_events t WHERE t.customer_ref = :r AND t.visibility = 'parties'",
    ),
    ("reports_filed", "reports t WHERE t.reporter_user_id = :u"),
    ("listing_reports_filed", "listing_reports t WHERE t.reporter_user_id = :u"),
    ("trade_ins", "trade_ins t WHERE t.owner_ref = :r"),
    (
        "trade_in_offers",
        "trade_in_offers t JOIN trade_ins i ON i.id = t.trade_in_id WHERE i.owner_ref = :r",
    ),
    ("organisation_memberships", "organization_members t WHERE t.user_id = :u"),
    (
        "organisation_invitations",
        "organization_invitations t WHERE t.phone_e164 IN (SELECT value_normalised "
        "FROM user_identifiers WHERE user_id = :u AND kind = 'phone')",
    ),
    ("inspections_asked", "inspections t WHERE t.requester_user_id = :u"),
    ("inspector_profile", "inspectors t WHERE t.user_id = :u"),
    (
        "inspector_reports",
        "inspection_reports t JOIN inspectors i ON i.id = t.inspector_id WHERE i.user_id = :u",
    ),
    (
        "inspector_payments",
        "cheki_remittances t JOIN inspectors i ON i.id = t.inspector_id WHERE i.user_id = :u",
    ),
    (
        "inspection_complaints",
        "inspection_complaints t JOIN inspections i ON i.id = t.inspection_id "
        "WHERE i.requester_user_id = :u",
    ),
    ("agent_earnings", "agent_earnings t WHERE t.agent_user_id = :u"),
    ("agent_payouts", "agent_payouts t WHERE t.agent_user_id = :u"),
    ("voice_attempts", "voice_attempts t WHERE t.user_id = :u"),
    ("follows", "follows t WHERE t.user_id = :u"),
    ("offer_consents", "marketing_consents t WHERE t.user_id = :u"),
    ("post_reports", "post_reports t WHERE t.reporter_user_id = :u"),
    ("shop_posts_written", "shop_posts t WHERE t.author_user_id = :u"),
    ("arrival_watches", "arrival_watches t WHERE t.user_id = :u"),
    ("arrival_preferences", "arrival_preferences t WHERE t.user_id = :u"),
    ("arrival_alerts", "arrival_alerts t WHERE t.user_id = :u"),
    ("arrival_reports", "arrival_reports t WHERE t.reporter_user_id = :u"),
    ("arrivals_written", "arrivals t WHERE t.author_user_id = :u"),
    ("uploaded_files", "media_assets t WHERE t.owner_user_id = :u"),
    ("repair_stories", "repair_stories t WHERE t.customer_ref = :r"),
    ("stories_written", "repair_stories t WHERE t.author_user_id = :u"),
    ("questions", "qa_questions t WHERE t.author_user_id = :u"),
    ("marks", "content_marks t WHERE t.user_id = :u"),
    ("community_blocks", "community_blocks t WHERE t.user_id = :u"),
    ("community_reports", "community_reports t WHERE t.reporter_user_id = :u"),
)


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: _clean(v) for k, v in value.items() if not any(p in k.lower() for p in SECRET_PARTS)
        }
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


async def build_export(session: AsyncSession, user_id: UUID, *, now: datetime) -> dict[str, Any]:
    params = {"u": user_id, "r": f"u:{user_id}"}
    tables: dict[str, list[Any]] = {}
    async with system_context(session):
        for name, source in EXPORT_SPEC:
            sql = f"SELECT to_jsonb(t) AS j FROM {source}"  # noqa: S608 - EXPORT_SPEC is a constant
            rows = await session.execute(text(sql), params)
            tables[name] = [_clean(r.j) for r in rows.all()]
    return {
        "generated_at": now.isoformat(),
        "subject": {"user_id": str(user_id)},
        "format": "rekebo-data-export/1",
        "about": (
            "Everything Rekebo holds about you, as JSON. Secrets and hashes are left out. "
            "Device serial numbers and IMEIs are stored encrypted and are not included."
        ),
        "tables": tables,
    }


# --- export requests ----------------------------------------------------------------------------


async def latest_export(session: AsyncSession, user_id: UUID) -> DataExport | None:
    return (
        await session.execute(
            select(DataExport)
            .where(DataExport.user_id == user_id)
            .order_by(DataExport.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def request_export(session: AsyncSession, user_id: UUID, *, now: datetime) -> DataExport:
    last = await latest_export(session, user_id)
    recent = last is not None and now - last.created_at < EXPORT_COOLDOWN
    if last is not None and recent and last.status in ("queued", "ready"):
        return last  # asking again returns the one in progress instead of piling up
    row = DataExport(user_id=user_id, status="queued", created_at=now, updated_at=now)
    session.add(row)
    await session.flush()
    await enqueue(session, EXPORT_REQUESTED, {"export_id": str(row.id)})
    return row


async def run_export(session: AsyncSession, export_id: UUID, *, now: datetime) -> DataExport | None:
    async with system_context(session):
        row = await session.get(DataExport, export_id)
        if row is None or row.status != "queued":
            return row
        bundle = await build_export(session, row.user_id, now=now)
        payload = json.dumps(bundle, default=str, ensure_ascii=False)
        row.payload = payload
        row.size_bytes = len(payload.encode())
        row.status, row.ready_at, row.expires_at = "ready", now, now + EXPORT_TTL
        row.updated_at = now
        await session.flush()
        return row


async def export_payload(
    session: AsyncSession, user_id: UUID, export_id: UUID, *, now: datetime
) -> str:
    row = await session.get(DataExport, export_id)
    if row is None or row.user_id != user_id:
        raise NotFound("privacy.export_not_found")
    if row.status != "ready" or row.payload is None or (row.expires_at and row.expires_at < now):
        raise Conflict("privacy.export_not_ready")
    row.downloaded_at = now
    await session.flush()
    return row.payload


async def expire_exports(session: AsyncSession, *, now: datetime) -> int:
    async with system_context(session):
        result = await session.execute(
            text(
                "UPDATE data_exports SET status = 'expired', payload = NULL, updated_at = :n "
                "WHERE status = 'ready' AND expires_at < :n"
            ),
            {"n": now},
        )
        return int(result.rowcount or 0)  # type: ignore[attr-defined]


# --- deletion -----------------------------------------------------------------------------------


async def blockers(session: AsyncSession, user_id: UUID) -> list[str]:
    """What stops an erasure right now. The person can settle each one themselves."""
    params = {"u": user_id, "r": f"u:{user_id}"}
    found: list[str] = []
    checks = (
        (
            "open_repair",
            f"SELECT 1 FROM tickets WHERE customer_ref = :r AND status NOT IN {OPEN_TICKET}",  # noqa: S608,
        ),
        (
            "assigned_repair",
            f"SELECT 1 FROM tickets WHERE technician_user_id = :u AND status NOT IN {OPEN_TICKET}",  # noqa: S608,
        ),
        (
            "open_dispute",
            f"SELECT 1 FROM disputes WHERE customer_ref = :r AND status IN {OPEN_DISPUTE}",  # noqa: S608,
        ),
        (
            "held_deposit",
            "SELECT 1 FROM deposits d WHERE d.customer_ref = :r AND (d.status = 'held' "
            "OR EXISTS (SELECT 1 FROM money_transfers t WHERE t.deposit_id = d.id "
            "AND t.status IN ('created','pending')))",
        ),
        (
            "sole_shop_owner",
            "SELECT 1 FROM memberships m JOIN businesses b ON b.id = m.business_id "
            "WHERE m.user_id = :u AND m.role = 'owner' AND b.status <> 'closed' "
            "AND NOT EXISTS (SELECT 1 FROM memberships o WHERE o.business_id = m.business_id "
            "AND o.role = 'owner' AND o.user_id <> :u)",
        ),
        (
            "sole_organisation_admin",
            "SELECT 1 FROM organization_members m JOIN organizations g "
            "ON g.id = m.organization_id "
            "WHERE m.user_id = :u AND m.role = 'admin' AND g.status <> 'closed' "
            "AND NOT EXISTS (SELECT 1 FROM organization_members o "
            "WHERE o.organization_id = m.organization_id "
            "AND o.role = 'admin' AND o.user_id <> :u)",
        ),
        (
            "open_inspections",
            "SELECT 1 FROM inspections j JOIN inspectors i ON i.id = j.inspector_id "
            "WHERE i.user_id = :u AND j.status = 'accepted'",
        ),
        (
            "inspection_fees_owed",
            "SELECT 1 FROM inspectors i JOIN ledger_accounts a ON a.owner_id = i.id "
            "JOIN ledger_entries e ON e.account_id = a.id "
            "WHERE i.user_id = :u AND a.code = 'inspector_receivable' "
            "HAVING sum(CASE e.direction WHEN 'debit' THEN e.amount ELSE -e.amount END) > 0",
        ),
        (
            "agent_money_owed",
            "SELECT 1 FROM agent_payouts WHERE agent_user_id = :u "
            "AND status IN ('pending','approved')",
        ),
    )
    async with system_context(session):
        for code, sql in checks:
            if (await session.execute(text(sql + " LIMIT 1"), params)).first() is not None:
                found.append(code)
    return found


async def pending_deletion(session: AsyncSession, user_id: UUID) -> DeletionRequest | None:
    return (
        await session.execute(
            select(DeletionRequest).where(
                DeletionRequest.user_id == user_id, DeletionRequest.status == "pending"
            )
        )
    ).scalar_one_or_none()


async def request_deletion(
    session: AsyncSession, user_id: UUID, *, now: datetime
) -> DeletionRequest:
    existing = await pending_deletion(session, user_id)
    if existing is not None:
        return existing
    found = await blockers(session, user_id)
    if found:
        raise AppError(
            "privacy.deletion_blocked",
            status=409,
            title="Settle these first",
            extra={"blockers": found},
        )
    row = DeletionRequest(
        user_id=user_id,
        status="pending",
        scheduled_for=now + GRACE,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def cancel_deletion(session: AsyncSession, user_id: UUID, *, now: datetime) -> None:
    row = await pending_deletion(session, user_id)
    if row is None:
        raise NotFound("privacy.no_pending_deletion")
    row.status, row.cancelled_at, row.updated_at = "cancelled", now, now
    await session.flush()


async def due_deletions(session: AsyncSession, now: datetime) -> list[DeletionRequest]:
    async with system_context(session):
        rows = await session.execute(
            select(DeletionRequest)
            .where(DeletionRequest.status == "pending", DeletionRequest.scheduled_for <= now)
            .limit(20)
        )
        return list(rows.scalars())


async def erase_rows(
    session: AsyncSession, hasher: Hasher, user_id: UUID, *, now: datetime
) -> tuple[dict[str, int], list[UUID]]:
    """The SQL half of an erasure (runs as the system role, inside the caller's transaction).
    Returns counts of what was changed and the ids of uploaded files for the caller to delete."""
    p = {"u": user_id, "r": f"u:{user_id}", "n": now}
    counts: dict[str, int] = {}

    async def run(name: str, sql: str, **extra: Any) -> None:
        result = await session.execute(text(sql), {**p, **extra})
        counts[name] = int(result.rowcount or 0)  # type: ignore[attr-defined]

    phone = (
        await session.execute(
            text(
                "SELECT value_normalised FROM user_identifiers "
                "WHERE user_id = :u AND kind = 'phone' LIMIT 1"
            ),
            p,
        )
    ).scalar_one_or_none()
    files = list(
        (
            await session.execute(text("SELECT id FROM media_assets WHERE owner_user_id = :u"), p)
        ).scalars()
    )
    # A person's repair stories go with them, including the public copies of the photos.
    story_photos = await session.execute(
        text(
            "SELECT unnest(ARRAY[before_photo_id, after_photo_id]) FROM repair_stories "
            "WHERE customer_ref = :r"
        ),
        p,
    )
    files = list(dict.fromkeys([*files, *(i for i in story_photos.scalars() if i)]))
    await run("repair_stories", "DELETE FROM repair_stories WHERE customer_ref = :r")
    await run(
        "stories_author",
        "UPDATE repair_stories SET author_user_id = NULL WHERE author_user_id = :u",
    )
    await run("questions", "DELETE FROM qa_questions WHERE author_user_id = :u")
    await run(
        "answers_author",
        "UPDATE qa_questions SET answered_by_user_id = NULL WHERE answered_by_user_id = :u",
    )
    await run("marks", "DELETE FROM content_marks WHERE user_id = :u")
    await run(
        "community_blocks",
        "DELETE FROM community_blocks WHERE user_id = :u OR blocked_user_id = :u",
    )
    await run("community_reports", "DELETE FROM community_reports WHERE reporter_user_id = :u")
    if phone:
        digest = hasher.digest("notify-phone", phone)
        # the opt-in ledger is evidence of consent: it is revoked, not deleted
        await run(
            "notification_opt_ins",
            "UPDATE notification_opt_ins SET revoked_at = :n "
            "WHERE phone_hash = :h AND revoked_at IS NULL",
            h=digest,
        )
        for table in ("whatsapp_windows", "inbound_messages"):
            await run(table, f"DELETE FROM {table} WHERE phone_hash = :h", h=digest)  # noqa: S608
        await run("message_log", "DELETE FROM notification_log WHERE phone_hash = :h", h=digest)
        await run(
            "organisation_invitations",
            "DELETE FROM organization_invitations WHERE phone_e164 = :phone",
            phone=phone,
        )
    await run("notification_log", "DELETE FROM notification_log WHERE user_id = :u")
    await run("voice_attempts", "DELETE FROM voice_attempts WHERE user_id = :u")
    await run("follows", "DELETE FROM follows WHERE user_id = :u")
    await run("post_reports", "DELETE FROM post_reports WHERE reporter_user_id = :u")
    await run(
        "offer_consents",
        "UPDATE marketing_consents SET revoked_at = :n, revoke_source = 'erasure' "
        "WHERE user_id = :u AND revoked_at IS NULL",
    )
    await run(
        "shop_posts_author",
        "UPDATE shop_posts SET author_user_id = NULL WHERE author_user_id = :u",
    )
    await run(
        "promotions_author",
        "UPDATE post_promotions SET requested_by_user_id = NULL WHERE requested_by_user_id = :u",
    )
    await run("arrival_watches", "DELETE FROM arrival_watches WHERE user_id = :u")
    await run("arrival_preferences", "DELETE FROM arrival_preferences WHERE user_id = :u")
    await run("arrival_alerts", "DELETE FROM arrival_alerts WHERE user_id = :u")
    await run("arrival_reports", "DELETE FROM arrival_reports WHERE reporter_user_id = :u")
    await run(
        "arrivals_author", "UPDATE arrivals SET author_user_id = NULL WHERE author_user_id = :u"
    )
    await run("push_tokens", "DELETE FROM push_tokens WHERE user_id = :u")
    await run("notifications", "DELETE FROM notifications WHERE user_id = :u")
    await run("notification_prefs", "DELETE FROM notification_prefs WHERE user_id = :u")
    await run("mfa_recovery_codes", "DELETE FROM mfa_recovery_codes WHERE user_id = :u")
    await run("mfa_factors", "DELETE FROM mfa_factors WHERE user_id = :u")
    await run("sessions", "DELETE FROM sessions WHERE user_id = :u")
    await run("identifiers", "DELETE FROM user_identifiers WHERE user_id = :u")
    await run("memberships", "DELETE FROM memberships WHERE user_id = :u")
    await run("organisation_memberships", "DELETE FROM organization_members WHERE user_id = :u")
    # What the organisation and the shops did stays theirs; it no longer names the person.
    for table, column in (
        ("organizations", "created_by_user_id"),
        ("organization_invitations", "invited_by_user_id"),
        ("fleet_requests", "created_by_user_id"),
        ("fleet_quotes", "created_by_user_id"),
    ):
        await run(
            f"{table}_author",
            f"UPDATE {table} SET {column} = NULL WHERE {column} = :u",  # noqa: S608
        )
    # Running requests stop; finished reports stay, cut loose from the people.
    await run(
        "inspections_cancelled",
        "UPDATE inspections SET status = 'cancelled' "
        "WHERE requester_user_id = :u AND status IN ('requested','accepted')",
    )
    await run(
        "inspections_asked",
        "UPDATE inspections SET requester_user_id = NULL, contact_phone = NULL, note = '' "
        "WHERE requester_user_id = :u",
    )
    await run(
        "inspection_complaints",
        "UPDATE inspection_complaints c SET detail = '' FROM inspections i "
        "WHERE i.id = c.inspection_id AND i.requester_user_id IS NULL",
    )
    await run(
        "inspector_profile",
        "UPDATE inspectors SET user_id = NULL, contact_phone = NULL, bio = '', "
        "display_name = '—', status = 'suspended', certified_until = NULL WHERE user_id = :u",
    )
    await run("technician_profiles", "DELETE FROM technician_profiles WHERE user_id = :u")
    await run("data_exports", "DELETE FROM data_exports WHERE user_id = :u")
    await run(
        "requests",
        "UPDATE requests SET contact_phone = NULL, description = '', share_phone = false "
        "WHERE requester_user_id = :u OR customer_ref = :r",
    )
    await run(
        "messages",
        "UPDATE conversation_messages m SET body = NULL, photo_media_ids = '{}', redacted_at = :n "
        "FROM conversations c WHERE c.id = m.conversation_id AND c.customer_ref = :r "
        "AND m.sender_kind = 'customer' AND m.redacted_at IS NULL",
    )
    await run("reviews", "UPDATE reviews SET body = NULL WHERE customer_ref = :r")
    for table in ("health_checks", "reminders"):
        await run(table, f"DELETE FROM {table} WHERE owner_ref = :r")  # noqa: S608
    await run("reminder_prefs", "DELETE FROM reminder_prefs WHERE user_id = :u")
    await run("device_notes", "DELETE FROM device_notes WHERE owner_ref = :r")
    await run("share_grants", "DELETE FROM share_grants WHERE owner_ref = :r")
    await run(
        "device_ownerships",
        "UPDATE device_ownerships SET nickname = NULL, acquired_from = NULL, price_amount = NULL, "
        "receipt_media_id = NULL WHERE owner_ref = :r",
    )
    await run("reports", "UPDATE reports SET reporter_user_id = NULL WHERE reporter_user_id = :u")
    await run(
        "listing_reports",
        "UPDATE listing_reports SET reporter_user_id = NULL WHERE reporter_user_id = :u",
    )
    # Running trade-ins go. Finished ones stay as prices paid, cut loose from the person.
    await run("trade_ins", "DELETE FROM trade_ins WHERE owner_ref = :r AND status <> 'completed'")
    await run(
        "trade_ins_completed",
        "UPDATE trade_ins SET owner_ref = 'erased', user_id = NULL, note = '' WHERE owner_ref = :r",
    )
    await run(
        "trade_in_offers_made",
        "UPDATE trade_in_offers SET created_by_user_id = NULL WHERE created_by_user_id = :u",
    )
    await run(
        "users",
        "UPDATE users SET display_name = NULL, status = 'deleted', deleted_at = :n, "
        "updated_at = :n WHERE id = :u",
    )
    return counts, files


async def finish_deletion(
    session: AsyncSession, row: DeletionRequest, counts: dict[str, int], *, now: datetime
) -> None:
    row.status, row.executed_at, row.updated_at = "done", now, now
    row.summary = {"changed": counts}
    await session.flush()
