"""Conversation rules without a database."""

from datetime import UTC, datetime, timedelta

from app.modules.conversations.service import pure

NOW = datetime(2027, 1, 10, tzinfo=UTC)


def facts(**over: object) -> pure.ThreadFacts:
    base: dict = {"request_status": "matched", "recipient_status": "interested"}  # type: ignore[type-arg]
    return pure.ThreadFacts(**{**base, **over})


def test_who_may_still_write() -> None:
    assert pure.closed_reason("shop", facts(), NOW) is None
    assert pure.closed_reason("shop", facts(recipient_status="declined"), NOW) == "declined"
    assert pure.closed_reason("customer", facts(recipient_status="declined"), NOW) is None
    for status in ("cancelled", "expired"):
        assert pure.closed_reason("customer", facts(request_status=status), NOW) == "request_closed"
    lost = facts(request_status="approved", recipient_status="interested")
    assert pure.closed_reason("shop", lost, NOW) == "not_chosen"
    assert pure.closed_reason("customer", lost, NOW) is None


def test_a_repair_thread_lasts_the_warranty_and_a_month() -> None:
    def done(days_ago: int, status: str = "collected") -> pure.ThreadFacts:
        return facts(
            request_status="approved",
            recipient_status="selected",
            ticket_status=status,
            ticket_closed_at=NOW - timedelta(days=days_ago),
            warranty_days=90,
        )

    assert pure.closed_reason("shop", done(119), NOW) is None
    assert pure.closed_reason("shop", done(121), NOW) == "repair_finished"
    assert pure.closed_reason("shop", done(31, "cancelled"), NOW) == "repair_finished"


def test_text_is_cleaned_and_codes_are_read() -> None:
    assert pure.clean_body("  a\u202eb\r\n\n\n\nc\x00 ") == "ab\n\nc"
    assert pure.clean_body(" \u200b ") is None
    assert pure.split_code("#k7qp2m9xr4tb: on my way") == ("K7QP2M9XR4TB", "on my way")
    assert pure.split_code("#hashtag hello") == (None, "#hashtag hello")


def test_quick_replies_fall_back_to_english() -> None:
    assert pure.quick_reply_body("shop", "on_my_way", "rw") == "I am on my way"
    assert pure.quick_reply_body("shop", "on_my_way", "fr") == "Je suis en route"
    assert pure.quick_reply_body("customer", "part_tomorrow", "en") is None
    for side in pure.QUICK_REPLIES.values():
        assert all({"en", "fr"} <= set(bodies) for bodies in side.values())
