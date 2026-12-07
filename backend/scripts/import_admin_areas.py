"""Import NISR sector / cell / village boundaries from a downloaded GeoJSON file.

    # 1. ALWAYS dry-run first and read the report (counts vs 416 / 2,148 / 14,837):
    uv run python scripts/import_admin_areas.py --level sector --file sectors.geojson --dry-run
    # 2. then for real, one level at a time (sector → cell → village; villages only when needed):
    uv run python scripts/import_admin_areas.py --level sector --file sectors.geojson

Runs as the migrator role (catalogue tables are read-only for the app). Field names default to the
NISR 2022 layers; override with --map '{"id":"SECTOR_ID","name":"Sector","parent_id":"District_ID","parent_name":"District"}'.
Licence: confirm NISR's reuse/attribution terms BEFORE publishing derived data (ADR-0019).
"""

import argparse
import asyncio
import json
import sys

from app.core.config import get_settings
from app.modules.geo.service import import_level
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


async def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--level", required=True, choices=["sector", "cell", "village"])
    ap.add_argument("--file", required=True, help="GeoJSON FeatureCollection")
    ap.add_argument("--map", help="JSON overriding the field names")
    ap.add_argument("--srid", type=int, default=4326, help="source CRS (default WGS84)")
    ap.add_argument("--dry-run", action="store_true", help="validate everything, then roll back")
    ap.add_argument("--allow-count-mismatch", action="store_true")
    args = ap.parse_args()

    with open(args.file, encoding="utf-8") as fh:
        collection = json.load(fh)
    engine = create_async_engine(get_settings().migrator_database_url)
    async with AsyncSession(engine) as session:
        report = await import_level(
            session,
            args.level,
            collection.get("features", []),
            fields=json.loads(args.map) if args.map else None,
            src_srid=args.srid,
        )
        print(
            f"{report.level}: {report.features} features | inserted {report.inserted}, updated {report.updated}, districts linked {report.districts_linked}"
        )
        for w in report.warnings:
            print("  WARNING:", w)
        for e in report.errors[:50]:
            print("  ERROR:", e)
        if len(report.errors) > 50:
            print(f"  … and {len(report.errors) - 50} more errors")
        bad = (not report.ok) or (report.warnings and not args.allow_count_mismatch)
        if args.dry_run or bad:
            await session.rollback()
            print("rolled back (dry run)" if args.dry_run else "rolled back: fix the errors above")
        else:
            await session.commit()
            print("committed")
    await engine.dispose()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
