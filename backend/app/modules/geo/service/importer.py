"""Import NISR administrative boundaries (sector → cell → village) from GeoJSON.

Written against NISR's published 2022 open-data layers (hierarchical numeric ids: province 1 digit,
district 2, sector 4, cell 6, village longer) but defensive: field names are configurable, every
problem is collected into a report instead of aborting on the first, and `dry_run` rolls back.
It cannot be validated against the real files from the build sandbox — the FIRST real run must be a
`--dry-run` whose report you read (counts vs the expected 416 / 2,148 / 14,837).
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7

EXPECTED = {"sector": 416, "cell": 2148, "village": 14837}
PARENT_LEVEL = {"sector": "district", "cell": "sector", "village": "cell"}
DEFAULT_FIELDS: dict[str, dict[str, str]] = {
    "sector": {
        "id": "sector_id",
        "name": "sector",
        "parent_id": "district_id",
        "parent_name": "district",
    },
    "cell": {"id": "cell_id", "name": "cell", "parent_id": "sector_id", "parent_name": "sector"},
    "village": {
        "id": "village_id",
        "name": "village",
        "parent_id": "cell_id",
        "parent_name": "cell",
    },
}
SIMPLIFY = {"sector": 0.00005, "cell": 0.00005, "village": 0.0001}  # degrees ≈ 5-10 m
BBOX = (28.8, -3.0, 31.0, -0.9)  # lng_min, lat_min, lng_max, lat_max (Rwanda, generous)


@dataclass
class Report:
    level: str
    features: int = 0
    inserted: int = 0
    updated: int = 0
    districts_linked: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _norm_name(value: str) -> str:
    s = unicodedata.normalize("NFD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _id(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    s = s[:-2] if s.endswith(".0") else s
    return s if re.fullmatch(r"\d{1,20}", s) else None


def _prop(props: dict[str, Any], name: str) -> Any:
    lowered = {k.lower(): v for k, v in props.items()}
    return lowered.get(name.lower())


def _in_bbox(geometry: dict[str, Any]) -> bool:
    xs: list[float] = []
    ys: list[float] = []

    def walk(c: Any) -> None:
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            xs.append(float(c[0]))
            ys.append(float(c[1]))
        elif isinstance(c, list):
            for item in c:
                walk(item)

    walk(geometry.get("coordinates"))
    return (
        bool(xs)
        and BBOX[0] <= min(xs)
        and max(xs) <= BBOX[2]
        and BBOX[1] <= min(ys)
        and max(ys) <= BBOX[3]
    )


async def _link_districts(
    session: AsyncSession, features: list[dict[str, Any]], fields: dict[str, str], report: Report
) -> None:
    """Attach NISR district ids to our 30 seeded districts, matching by normalised name."""
    seen: dict[str, str] = {}
    for f in features:
        props = f.get("properties") or {}
        did, dname = _id(_prop(props, fields["parent_id"])), _prop(props, fields["parent_name"])
        if did and dname:
            seen[did] = str(dname)
    rows = (
        await session.execute(
            text("SELECT id, name_en, nisr_id FROM admin_areas WHERE level='district'")
        )
    ).all()
    by_name = {_norm_name(n): (i, nisr) for i, n, nisr in rows}
    for did, dname in seen.items():
        hit = by_name.get(_norm_name(dname))
        if hit is None:
            report.errors.append(
                f"district {dname!r} (id {did}) matches none of our seeded districts"
            )
            continue
        area_id, existing = hit
        if existing and existing != did:
            report.errors.append(
                f"district {dname!r} already linked to {existing}, dataset says {did}"
            )
        elif existing is None:
            await session.execute(
                text("UPDATE admin_areas SET nisr_id=:n WHERE id=:i"), {"n": did, "i": area_id}
            )
            report.districts_linked += 1


async def import_level(
    session: AsyncSession,
    level: str,
    features: Iterable[dict[str, Any]],
    *,
    fields: dict[str, str] | None = None,
    src_srid: int = 4326,
    simplify: float | None = None,
) -> Report:
    """Upsert one level. Re-runnable: rows are keyed by `nisr_id`."""
    if level not in DEFAULT_FIELDS:
        raise ValueError(f"level must be one of {sorted(DEFAULT_FIELDS)}")
    f = {**DEFAULT_FIELDS[level], **(fields or {})}
    feats = list(features)
    report = Report(level=level, features=len(feats))
    tolerance = SIMPLIFY[level] if simplify is None else simplify

    if level == "sector":
        await _link_districts(session, feats, f, report)
    parents = {
        nisr: i
        for i, nisr in (
            await session.execute(
                text("SELECT id, nisr_id FROM admin_areas WHERE level=:l AND nisr_id IS NOT NULL"),
                {"l": PARENT_LEVEL[level]},
            )
        ).all()
    }
    seen_ids: set[str] = set()
    import json as _json

    for n, feat in enumerate(feats, 1):
        props, geom = feat.get("properties") or {}, feat.get("geometry")
        raw_id = _prop(props, f["id"])
        nid, name = _id(raw_id), _prop(props, f["name"])
        pid = _id(_prop(props, f["parent_id"]))
        label = f"feature #{n} ({name or nid or '?'})"
        if not nid or not name:
            problem = (
                f"invalid id {raw_id!r} (expected digits)"
                if raw_id not in (None, "") and not nid
                else f"missing {f['id']!r} or {f['name']!r}"
            )
            report.errors.append(f"{label}: {problem}")
            continue
        if nid in seen_ids:
            report.errors.append(f"{label}: duplicate id {nid}")
            continue
        seen_ids.add(nid)
        if pid not in parents:
            report.errors.append(
                f"{label}: parent id {pid} not found at level {PARENT_LEVEL[level]}"
            )
            continue
        if not geom or geom.get("type") not in ("Polygon", "MultiPolygon"):
            report.errors.append(f"{label}: geometry is not a polygon")
            continue
        if src_srid == 4326 and not _in_bbox(geom):
            report.errors.append(
                f"{label}: coordinates fall outside Rwanda (wrong CRS? try --srid)"
            )
            continue
        exists = (
            await session.execute(text("SELECT 1 FROM admin_areas WHERE nisr_id=:n"), {"n": nid})
        ).first()
        geom_sql = (
            "ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SimplifyPreserveTopology("
            "ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(:g), :srid), 4326), :tol)), 3))"
        )
        await session.execute(
            text(
                f"""
                INSERT INTO admin_areas (id, country_code, level, parent_id, code, nisr_id, name_rw, name_en, name_fr, geom, centroid)
                VALUES (:id, 'RW', :level, :parent, :code, :nid, :name, :name, :name, {geom_sql},
                        ST_PointOnSurface({geom_sql})::geography)
                ON CONFLICT (nisr_id) WHERE nisr_id IS NOT NULL DO UPDATE
                SET name_rw=EXCLUDED.name_rw, name_en=EXCLUDED.name_en, name_fr=EXCLUDED.name_fr,
                    parent_id=EXCLUDED.parent_id, geom=EXCLUDED.geom, centroid=EXCLUDED.centroid, updated_at=now()
                """  # noqa: S608
            ),
            {
                "id": uuid7(),
                "level": level,
                "parent": parents[pid],
                "code": f"NISR-{nid}",
                "nid": nid,
                "name": str(name).strip(),
                "g": _json.dumps(geom),
                "srid": src_srid,
                "tol": tolerance,
            },
        )
        report.updated += 1 if exists else 0
        report.inserted += 0 if exists else 1

    expected = EXPECTED[level]
    got = report.inserted + report.updated
    if got != expected:
        report.warnings.append(f"expected {expected} {level}s, imported {got}")
    return report
