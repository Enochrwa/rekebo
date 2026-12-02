# ADR-0001: Monorepo with backend, frontend, mobile and shared packages

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Web and mobile share API contract, tokens, strings and validators. Backend is Python; the rest is TypeScript. Founder is solo; split repos would multiply overhead.

## Decision
One repository. Top-level folders: backend, frontend, mobile, packages, infra, docs. JS workspaces via pnpm + Turborepo; Python via uv inside backend/. Expo-in-monorepo specifics (Metro config, hoisting) verified in S0-03.

## Consequences
+ One PR can change contract and both clients. + Shared packages prevent drift. − Mixed toolchains need path-filtered CI. Splitting later is possible because boundaries are folders with their own manifests.
