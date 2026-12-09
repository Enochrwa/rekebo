import json

import pytest
from app.modules.geo.service import import_level
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import auth, create_shop, lookups, sign_in

pytestmark = pytest.mark.db


def square(lng: float, lat: float, size: float = 0.02) -> dict:  # type: ignore[type-arg]
    ring = [[lng, lat], [lng + size, lat], [lng + size, lat + size], [lng, lat + size], [lng, lat]]
    return {"type": "Polygon", "coordinates": [ring]}


def feat(props: dict, geom: dict | None) -> dict:  # type: ignore[type-arg]
    return {"type": "Feature", "properties": props, "geometry": geom}


def sector(sid: str, name: str, did: str, dname: str, lng: float, lat: float) -> dict:  # type: ignore[type-arg]
    return feat(
        {"sector_id": sid, "sector": name, "district_id": did, "district": dname}, square(lng, lat)
    )


# ---- importer --------------------------------------------------------------------------------
async def test_importer_links_districts_imports_and_is_rerunnable(migrated: AsyncEngine) -> None:
    feats = [
        sector("1201", "Remera", "12", "Gasabo", 30.05, -1.96),
        sector(
            "1202", "Kimironko", "12", "GASABO", 30.08, -1.96
        ),  # district names are matched loosely
        sector("1301", "Niboye", "13", "Kicukiro", 30.09, -1.99),
    ]
    async with AsyncSession(migrated) as s:
        rep = await import_level(s, "sector", feats)
        assert (rep.inserted, rep.updated, rep.districts_linked) == (3, 0, 2)
        assert not rep.errors and len(rep.warnings) == 1 and "expected 416" in rep.warnings[0]
        rows = (
            await s.execute(
                text(
                    "SELECT s.name_en, s.nisr_id, d.name_en, ST_IsValid(s.geom), GeometryType(s.geom), s.centroid IS NOT NULL "
                    "FROM admin_areas s JOIN admin_areas d ON d.id = s.parent_id WHERE s.nisr_id IN ('1201','1202','1301') ORDER BY s.nisr_id"
                )
            )
        ).all()
        assert [tuple(r) for r in rows] == [
            ("Remera", "1201", "Gasabo", True, "MULTIPOLYGON", True),
            ("Kimironko", "1202", "Gasabo", True, "MULTIPOLYGON", True),
            ("Niboye", "1301", "Kicukiro", True, "MULTIPOLYGON", True),
        ]
        again = await import_level(s, "sector", feats)  # idempotent: updates in place
        assert (again.inserted, again.updated, again.districts_linked) == (0, 3, 0)
        await s.rollback()  # leaves the shared test database untouched


async def test_importer_builds_the_hierarchy_down_to_villages(migrated: AsyncEngine) -> None:
    sec = sector("1201", "Remera", "12", "Gasabo", 30.05, -1.96)
    cell = feat(
        {"cell_id": "120101", "cell": "Rukiri I", "sector_id": "1201", "sector": "Remera"},
        square(30.05, -1.96, 0.01),
    )
    village = feat(
        {"village_id": "12010101", "village": "Amahoro", "cell_id": "120101", "cell": "Rukiri I"},
        square(30.05, -1.96, 0.005),
    )
    async with AsyncSession(migrated) as s:
        await import_level(s, "sector", [sec])
        assert not (await import_level(s, "cell", [cell])).errors
        assert not (await import_level(s, "village", [village])).errors
        chain = (
            await s.execute(
                text(
                    "SELECT v.name_en, c.name_en, s.name_en, d.name_en FROM admin_areas v JOIN admin_areas c ON c.id = v.parent_id "
                    "JOIN admin_areas s ON s.id = c.parent_id JOIN admin_areas d ON d.id = s.parent_id WHERE v.nisr_id = '12010101'"
                )
            )
        ).one()
        assert tuple(chain) == ("Amahoro", "Rukiri I", "Remera", "Gasabo")
        await s.rollback()


async def test_importer_reports_every_problem_instead_of_stopping(migrated: AsyncEngine) -> None:
    bad = [
        sector("9901", "Orphan", "99", "Atlantis", 30.05, -1.96),  # district we do not have
        feat({"sector": "No Id", "district_id": "12", "district": "Gasabo"}, square(30.05, -1.96)),
        sector("1201", "Good", "12", "Gasabo", 30.05, -1.96),
        sector("1201", "Duplicate", "12", "Gasabo", 30.06, -1.96),
        feat(
            {"sector_id": "1203", "sector": "Point", "district_id": "12", "district": "Gasabo"},
            {"type": "Point", "coordinates": [30, -1.9]},
        ),
        feat(
            {"sector_id": "1204", "sector": "NoGeom", "district_id": "12", "district": "Gasabo"},
            None,
        ),
        sector(
            "1205", "Meters", "12", "Gasabo", 500_000.0, 9_800_000.0
        ),  # projected coordinates, wrong CRS
        sector("12x6", "BadId", "12", "Gasabo", 30.05, -1.96),
    ]
    async with AsyncSession(migrated) as s:
        rep = await import_level(s, "sector", bad)
        text_ = " | ".join(rep.errors)
        assert rep.inserted == 1 and not rep.ok
        for needle in (
            "Atlantis",
            "missing",
            "duplicate id 1201",
            "not a polygon",
            "outside Rwanda",
            "12x6",
        ):
            assert needle in text_, needle
        await s.rollback()


async def test_importer_validates_arguments(migrated: AsyncEngine) -> None:
    async with AsyncSession(migrated) as s:
        with pytest.raises(ValueError):
            await import_level(s, "province", [])
        rep = await import_level(
            s, "cell", [feat({"cell_id": "1", "cell": "x", "sector_id": "404"}, square(30, -1.9))]
        )
        assert any("parent id 404" in e for e in rep.errors)
        custom = await import_level(
            s,
            "sector",
            [
                feat(
                    {"SID": "7701", "NAME": "Custom", "DID": "12", "DNAME": "Gasabo"},
                    square(30.05, -1.96),
                )
            ],
            fields={"id": "SID", "name": "NAME", "parent_id": "DID", "parent_name": "DNAME"},
        )
        assert custom.ok and custom.inserted == 1
        await s.rollback()


# ---- the pin refines the shop's area ---------------------------------------------------------
async def _ensure_test_sector(
    admin_engine: AsyncEngine, code: str, district_code: str, lng: float, lat: float
) -> str:
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO admin_areas (id, country_code, level, parent_id, code, name_rw, name_en, name_fr, geom) "
                "SELECT gen_random_uuid(), 'RW', 'sector', d.id, :code, 'Test Sector', 'Test Sector', 'Test Sector', "
                "ST_Multi(ST_GeomFromText(:wkt, 4326)) FROM admin_areas d WHERE d.code = :dc "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {
                "code": code,
                "dc": district_code,
                "wkt": f"POLYGON(({lng} {lat},{lng + 0.02} {lat},{lng + 0.02} {lat + 0.02},{lng} {lat + 0.02},{lng} {lat}))",
            },
        )
        return (
            await conn.execute(text("SELECT id FROM admin_areas WHERE code = :c"), {"c": code})
        ).scalar_one()  # type: ignore[no-any-return]


async def test_pin_inside_a_known_sector_stores_sector_precision(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    lk = await lookups(env)
    kicukiro = next(a for a in lk["areas"] if a["code"].endswith("KICUKIRO"))
    gasabo = lk["district"]
    # (lng 30.10-30.12, lat -1.99..-1.97): away from the pin other tests use (-1.9441, 30.0619)
    sector_id = str(
        await _ensure_test_sector(
            admin_engine, "TEST-SECTOR-KICUKIRO", kicukiro["code"], 30.10, -1.99
        )
    )
    pin = {"lat": -1.98, "lng": 30.11}

    shop = await create_shop(env, t, admin_area_id=kicukiro["id"], location=pin)
    assert (
        shop["area"]["id"] == sector_id
        and shop["area"]["level"] == "sector"
        and shop["area"]["name"] == "Test Sector"
    )
    assert shop["area"]["parent_name"] == "Kicukiro"

    # wrong district for that pin → rejected, never silently stored
    lk_body = {
        "name": "Mismatch Shop",
        "slug": "mismatch-" + shop["slug"][-6:],
        "admin_area_id": gasabo["id"],
        "category_ids": [lk["cats"][0]["id"]],
        "location": pin,
    }
    r = await env.client.post("/v1/businesses", json=lk_body, headers=auth(t))
    assert r.status_code == 422 and r.json()["errors"] == [
        {"field": "location", "code": "location.area_mismatch"}
    ]

    # a pin outside every loaded polygon keeps the owner's choice
    far = await create_shop(
        env, t, admin_area_id=kicukiro["id"], location={"lat": -2.2, "lng": 29.9}
    )
    assert far["area"]["level"] == "district" and far["area"]["name"] == "Kicukiro"

    # updating the pin re-resolves the area
    r = await env.client.patch(
        f"/v1/businesses/{far['id']}", json={"location": pin}, headers=auth(t)
    )
    assert r.status_code == 200 and r.json()["area"]["id"] == sector_id
    r = await env.client.patch(
        f"/v1/businesses/{far['id']}", json={"admin_area_id": gasabo["id"]}, headers=auth(t)
    )
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "location.area_mismatch"

    # sectors are browsable under their district
    listed = (
        await env.client.get(
            "/v1/admin-areas", params={"parent_id": kicukiro["id"], "level": "sector"}
        )
    ).json()
    assert sector_id in {a["id"] for a in listed}


async def test_default_pin_is_untouched_when_no_polygons_cover_it(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)  # standard test pin (-1.9441, 30.0619), no polygon covers it
    assert shop["area"]["level"] == "district" and shop["area"]["name"] == "Gasabo"
    _ = json
