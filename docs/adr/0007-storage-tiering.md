# ADR-0007: Object-storage tiering with S3 abstraction

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
No large free Rwanda-resident storage exists. Public assets are non-personal; evidence and receipts are personal/sensitive.

## Decision
ObjectStorage interface over the S3 API. Public bucket: Cloudflare R2 (10 GB free, zero egress) for C0 data only. Private bucket: S3-compatible storage hosted in Rwanda for C2/C3 with signed URLs. media_assets records classification and bucket.

## Consequences
+ Free tier used safely; upgrades are config. − Two storage systems to operate.
