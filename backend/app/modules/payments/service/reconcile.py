"""Compare what the provider says it did with what our books say (S17).

The file is CSV with the header `reference,type,status,amount,fee,currency`: `type` is collect,
release or refund; only rows with status `succeeded` move money. An adapter for a real provider
converts its settlement report into this shape."""

import csv
import io
from dataclasses import dataclass

HEADER = ("reference", "type", "status", "amount", "fee", "currency")
TYPES = ("collect", "release", "refund")
MAX_ROWS = 5000


@dataclass(frozen=True)
class Row:
    reference: str
    kind: str
    amount: int
    fee: int
    currency: str


@dataclass(frozen=True)
class Issue:
    reference: str
    issue: str
    ours: int | None = None
    theirs: int | None = None


class BadFile(ValueError):
    pass


def parse(text: str) -> list[Row]:
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    lines = [line for line in reader if any(cell.strip() for cell in line)]
    if not lines or tuple(c.strip().lower() for c in lines[0]) != HEADER:
        raise BadFile("header")
    if len(lines) - 1 > MAX_ROWS:
        raise BadFile("too_many_rows")
    rows: list[Row] = []
    for number, line in enumerate(lines[1:], start=2):
        if len(line) != len(HEADER):
            raise BadFile(f"line {number}")
        reference, kind, status, amount, fee, currency = (c.strip() for c in line)
        kind, status = kind.lower(), status.lower()
        digits = (amount, fee or "0")
        if not (0 < len(reference) <= 40) or kind not in TYPES or len(currency) != 3:
            raise BadFile(f"line {number}")
        if not all(d.isascii() and d.isdigit() and len(d) <= 12 for d in digits):
            raise BadFile(f"line {number}")
        if status == "succeeded":
            rows.append(Row(reference, kind, int(digits[0]), int(digits[1]), currency.upper()))
    return rows


def compare(ours: dict[str, Row], theirs: list[Row], *, known: set[str]) -> tuple[int, list[Issue]]:
    """`known` holds references we have on record but not as money that moved."""
    issues: list[Issue] = []
    seen: set[str] = set()
    matched = 0
    for row in theirs:
        if row.reference in seen:
            issues.append(Issue(row.reference, "duplicate", theirs=row.amount))
            continue
        seen.add(row.reference)
        mine = ours.get(row.reference)
        if mine is None:
            problem = "state_mismatch" if row.reference in known else "missing_here"
            issues.append(Issue(row.reference, problem, theirs=row.amount))
        elif (mine.kind, mine.currency) != (row.kind, row.currency):
            issues.append(Issue(row.reference, "type_mismatch", mine.amount, row.amount))
        elif mine.amount != row.amount:
            issues.append(Issue(row.reference, "amount_mismatch", mine.amount, row.amount))
        elif mine.fee != row.fee:
            issues.append(Issue(row.reference, "fee_mismatch", mine.fee, row.fee))
        else:
            matched += 1
    issues += [
        Issue(ref, "missing_at_provider", ours=row.amount)
        for ref, row in sorted(ours.items())
        if ref not in seen
    ]
    return matched, issues
