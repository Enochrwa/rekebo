# Drill log

One line per drill: date, who, result JSON. The launch gate needs a **passed restore drill within the last 30 days**.

| Date (UTC) | Drill | Environment | Result |
|---|---|---|---|
| 2026-12-21 | restore | CI-equivalent sandbox, PostgreSQL 16 + PostGIS, schema 0013 | `{"drill":"restore","tables_compared":79,"schema_version":"0013","tamper_detected":true,"result":"pass"}` |
| 2026-12-21 | migration rehearsal | restored copy at 0012 → head | `{"drill":"migration","head":"0013","downgrade_roundtrip":"ok","row_counts":"unchanged","result":"pass"}` |

The first real drill against the Rwanda secondary provider is part of the production cut-over (S11-06) and must be logged here before launch.
