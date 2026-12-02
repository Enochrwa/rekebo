# ADR-0016: MapLibre, OpenStreetMap/PMTiles and a seeded Rwanda admin hierarchy

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Map fees and key abuse; users often decline location; discovery must work by district.

## Decision
MapLibre clients; Protomaps PMTiles basemap hosted on public bucket; admin_areas hierarchy seeded from official/OSM data; PostGIS for nearest queries; list view default; location permission requested lazily.

## Consequences
+ No per-load fees, resilient without GPS. − Basemap styling and tile updates are ours.
