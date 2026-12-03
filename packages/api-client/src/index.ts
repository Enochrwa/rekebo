/**
 * Typed Rekebo API client. `schema.d.ts` is GENERATED from backend/openapi/openapi.json —
 * never edit it by hand (`pnpm api:generate`). Hand-written fetch calls to Rekebo endpoints
 * are not allowed (docs/architecture/api-design.md).
 */
export type { paths, components } from './schema.d.ts';
export * from './client.ts';
export * from './auth.ts';
export * from './messages.ts';
