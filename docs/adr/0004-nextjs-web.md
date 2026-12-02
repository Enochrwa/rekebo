# ADR-0004: Next.js App Router for the website, PWA, dashboard and admin

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Public Duka pages must be fast, indexable, shareable on WhatsApp (OpenGraph). Dashboard and customer app are interactive.

## Decision
Next.js + React + TypeScript, Server Components for public pages, TanStack Query for authenticated screens, Serwist PWA, self-hosted standalone container in Rwanda.

## Consequences
+ SEO and light pages. − Node runtime to operate. Pure SPA rejected for SEO; static export rejected for dynamic tenant pages.
