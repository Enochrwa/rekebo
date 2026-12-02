# ADR-0005: Expo (New Architecture) for the mobile app

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Android-first users on modest phones; founder has Expo experience; code sharing with web via packages.

## Decision
Expo with Expo Router, New Architecture only, development builds (not Expo Go) for anything native, own UI primitives on shared tokens, EAS Update for JS-only fixes, store release for native changes.

## Consequences
+ Fast iteration, shared TS. − Must stay within one SDK of latest; SDK upgrades are scheduled chores (S12, S18, S24). Styling libraries with churn (NativeWind/Tamagui) rejected.
