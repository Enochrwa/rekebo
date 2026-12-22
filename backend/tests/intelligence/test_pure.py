from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.devices.schemas import HealthIn
from app.modules.impact import service as impact
from app.modules.intelligence.service import pure

NOW = datetime(2027, 6, 1, tzinfo=UTC)


def test_assessment_takes_the_worst_finding_first() -> None:
    overall, findings = pure.assess({"storage": "low", "battery": "swollen"})
    assert overall == "act" and findings[0]["code"] == "battery_swollen"
    assert pure.assess({"powers_on": "yes"}) == ("good", [])


def test_unknown_answers_are_refused() -> None:
    assert pure.clean_answers({"battery": "explosive"}) is None
    assert pure.clean_answers({"colour": "red"}) is None
    assert pure.clean_answers({}) is None


def test_warranty_reminder_is_before_the_end_and_never_after_it() -> None:
    plan = pure.warranty_plan(seq=3, repaired_at=NOW, warranty_days=90, lead_days=14, now=NOW)
    assert plan and plan.due_at == NOW + timedelta(days=76)
    late = NOW + timedelta(days=91)
    assert (
        pure.warranty_plan(seq=3, repaired_at=NOW, warranty_days=90, lead_days=14, now=late) is None
    )
    assert (
        pure.warranty_plan(seq=3, repaired_at=NOW, warranty_days=0, lead_days=14, now=NOW) is None
    )


def test_battery_reminders_do_not_pile_up() -> None:
    plan = pure.battery_plan(seq=1, checked_at=NOW, interval_days=90, now=NOW + timedelta(days=400))
    assert plan.source_ref == "check:1:4" and plan.due_at == NOW + timedelta(days=360)


def test_repair_statistics_hide_small_numbers() -> None:
    four = [(str(i), "screen") for i in range(4)]
    assert pure.repair_stats(four) == (0, [])
    count, rows = pure.repair_stats([*four, ("9", "battery")])
    assert count == 5 and rows == []  # neither component reaches five devices


def test_impact_counts_a_device_once_and_hides_small_totals() -> None:
    device = uuid4()
    one = impact.estimate([(device, "smartphones"), (device, "smartphones")])
    assert one == impact.Estimate(1, 180)
    assert impact.public_estimate([(uuid4(), "laptops") for _ in range(9)]) is None


def test_localised_lines_skip_untranslated_placeholders() -> None:
    items = [{"en": "Good camera", "rw": "[rw-todo] Good camera", "fr": "Bon appareil photo"}]
    assert pure.localised(items, "rw") == ["Good camera"]
    assert pure.localised(items, "fr") == ["Bon appareil photo"]


def test_every_answer_is_a_value_the_passport_accepts() -> None:
    for question, answers in pure.QUESTIONS.items():
        for answer in answers:
            HealthIn.model_validate(pure.passport_fields({question: answer}))
