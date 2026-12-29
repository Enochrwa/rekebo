import { messages } from '@rekebo/i18n';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { decisionBody, toReasonCode, validateDecision, validReason } from '@/features/admin/rules';
import { normaliseKitCode, validKitCode } from '@/features/agent/visit';
import { emptyChecklist, validatePremises, type PremisesForm } from '@/features/agent/premises';
import { previewTitle, validateAnswers, validatePrices, type TemplateField } from '@/features/catalogue/validation';
import { emptySearch, parseSearch, serializeSearch, toApiQuery } from '@/features/find/search-state';
import { navEntries } from '@/features/nav/app-nav';
import { validateRequest } from '@/features/verification/rules';
import { ApiError } from '@rekebo/api-client';
import { problemRef } from '@/lib/api-errors';
import { distanceLabel, priceRange } from '@/lib/format';
import { freshnessInfo } from '@/lib/freshness';

describe('search state', () => {
  it('round-trips through the query string and drops defaults', () => {
    const s = { ...emptySearch, q: ' screen ', district: 'd1', categories: ['c1', 'c2'], minTier: 'verified' as const };
    const qs = serializeSearch(s);
    expect(qs).toBe('q=screen&district=d1&category=c1&category=c2&tier=verified');
    expect(parseSearch(new URLSearchParams(qs))).toEqual({ ...s, q: 'screen' });
    expect(serializeSearch(emptySearch)).toBe('');
  });
  it('ignores malformed values from a hand-edited link', () => {
    const s = parseSearch(new URLSearchParams('tier=gold&sort=weird&q=' + 'x'.repeat(200)));
    expect(s.minTier).toBe('none');
    expect(s.sort).toBe('relevance');
    expect(s.q).toHaveLength(80);
  });
  it('only sends position and distance sort when near-me has coordinates, rounded', () => {
    const near = { ...emptySearch, near: true, sort: 'distance' as const };
    expect(toApiQuery(near, null)).not.toHaveProperty('lat');
    expect(toApiQuery(near, null).sort).toBe('relevance');
    const q = toApiQuery(near, { lat: -1.94412345, lng: 30.06191234 }, 'cur');
    expect(q).toMatchObject({ lat: -1.944, lng: 30.062, sort: 'distance', cursor: 'cur' });
  });
});

describe('freshness and formatting', () => {
  const now = new Date('2026-12-10T12:00:00Z');
  it('labels by bucket with a real relative date', () => {
    const f = freshnessInfo('stale', '2026-11-01T12:00:00Z', now, 'en');
    expect(f.key).toBe('freshness.stale');
    expect(f.tone).toBe('warn');
    expect(f.values.when).toMatch(/ago/);
    expect(freshnessInfo('fresh', null, now, 'en')).toMatchObject({ tone: 'good', values: { when: '' } });
  });
  it('formats price ranges and distances', () => {
    expect(priceRange(12000, 15000, 'en')).toBe('12,000 – 15,000 RWF');
    expect(priceRange(null, null)).toBeNull();
    expect(distanceLabel(1234)).toEqual({ value: '1.2', unit: 'km' });
    expect(distanceLabel(342)).toEqual({ value: '340', unit: 'm' });
  });
});

describe('template answers', () => {
  const fields: TemplateField[] = [
    { key: 'brand', kind: 'select', required: true, label: 'Brand', options: ['Apple', 'Samsung'] },
    { key: 'model', kind: 'text', required: true, label: 'Model', options: [] },
    { key: 'note', kind: 'text', required: false, label: 'Note', options: [] },
  ];
  it('flags missing, invalid and too-long answers', () => {
    expect(validateAnswers(fields, {})).toEqual({ brand: 'field.required', model: 'field.required' });
    expect(validateAnswers(fields, { brand: 'Nokia', model: 'x'.repeat(61) })).toEqual({ brand: 'field.invalid_option', model: 'field.too_long' });
    expect(validateAnswers(fields, { brand: 'Apple', model: ' iPhone  12 ' })).toEqual({});
  });
  it('previews the title and validates prices', () => {
    expect(previewTitle('{brand} {model} screen ({size})', { brand: 'Apple', model: '12' })).toBe('Apple 12 screen');
    expect(validatePrices({ min: '12 000', max: '15,000' })).toMatchObject({ min: 12000, max: 15000, error: null });
    expect(validatePrices({ min: '20', max: '10' }).error).toBe('order');
    expect(validatePrices({ min: 'abc', max: '' }).error).toBe('invalid');
  });
});

describe('admin decision rules', () => {
  const base = { decision: 'approve' as const, identityChecked: false, premisesChecked: false, reason: '' as const, note: '' };
  it('approve needs both attestations', () => {
    expect(validateDecision(base)).toBe('verification.attestation_required');
    expect(validateDecision({ ...base, identityChecked: true })).toBe('verification.attestation_required');
    expect(validateDecision({ ...base, identityChecked: true, premisesChecked: true })).toBeNull();
  });
  it('reject needs a reason and needs_info needs a note', () => {
    expect(validateDecision({ ...base, decision: 'reject' })).toBe('verification.reason_required');
    expect(validateDecision({ ...base, decision: 'reject', reason: 'duplicate' })).toBeNull();
    expect(validateDecision({ ...base, decision: 'needs_info', note: '  ' })).toBe('verification.note_required');
    expect(decisionBody({ ...base, decision: 'needs_info', note: 'more' })).toMatchObject({ decision: 'needs_info', note: 'more', identity_checked: false });
  });
  it('normalises reason codes', () => {
    expect(toReasonCode(' Fraud Report! ')).toBe('fraud_report');
    expect(validReason('ab')).toBe(false);
    expect(validReason('fraud_report')).toBe(true);
  });
});

describe('agent premises validation', () => {
  const ok: PremisesForm = { checklist: Object.fromEntries(Object.keys(emptyChecklist()).map((k) => [k, true])) as never, ownerConsented: true, photoCount: 3, pin: { lat: -1.9, lng: 30 }, result: 'pass' };
  it('a pass needs checklist, consent, 3 photos and a pin', () => {
    expect(validatePremises(ok)).toEqual([]);
    expect(validatePremises({ ...ok, photoCount: 2 })).toEqual(['premises.photos_missing']);
    expect(validatePremises({ ...ok, ownerConsented: false })).toEqual(['premises.consent_missing']);
    expect(validatePremises({ ...ok, pin: null })).toEqual(['premises.no_pin']);
    expect(validatePremises({ ...ok, checklist: emptyChecklist() })).toEqual(['premises.checklist_failed']);
  });
  it('fail / follow_up only need a pin', () => {
    expect(validatePremises({ ...ok, result: 'fail', photoCount: 0, ownerConsented: false })).toEqual([]);
    expect(validatePremises({ ...ok, result: 'follow_up', pin: null })).toEqual(['premises.no_pin']);
  });
  it('has exactly the five server checklist keys', () => {
    expect(Object.keys(emptyChecklist())).toEqual(['signage_visible', 'address_matches', 'equipment_present', 'owner_present', 'open_for_business']);
  });
  it('normalises kit codes', () => {
    expect(normaliseKitCode('ab12-cd3o')).toBe('AB12CD30');
    expect(validKitCode('AB12CD30')).toBe(true);
    expect(validKitCode('AB12')).toBe(false);
  });
});

describe('verification, nav and problems', () => {
  it('needs two evidence files', () => {
    expect(validateRequest(1, '')).toBe('verification.evidence_required');
    expect(validateRequest(2, '')).toBeNull();
  });
  it('navigation is role-aware', () => {
    const keys = (r: string[] | null, a: boolean, c = 0) => navEntries(r, a, c).map((e) => e.key);
    expect(keys(null, false)).toEqual(['find', 'market', 'request', 'signIn']);
    expect(keys([], true)).toEqual(['find', 'market', 'request', 'requests', 'repairs', 'devices', 'messages', 'fleet', 'cheki', 'shops', 'notices', 'account']);
    expect(keys(['agent'], true, 2)).toEqual(['find', 'market', 'request', 'requests', 'repairs', 'devices', 'messages', 'fleet', 'cheki', 'shops', 'claims', 'agent', 'notices', 'account']);
    expect(keys(['moderator'], true)).toContain('admin');
  });
  it('plan limits become friendly copy with the number', () => {
    const e = new ApiError(403, 'entitlement.limit_reached', { capability: 'catalog.items_max', limit: 100 });
    expect(problemRef(e)).toEqual({ key: 'problems.limits.catalog_items_max', values: { limit: 100 } });
    const v = new ApiError(422, 'validation.failed', { errors: [{ field: 'result', code: 'premises.too_far' }] });
    expect(problemRef(v).key).toBe('problems.premises.too_far');
  });
});

describe('i18n coverage', () => {
  const walk = (d: string): string[] => readdirSync(d).flatMap((f) => { const p = join(d, f); return statSync(p).isDirectory() ? walk(p) : /\.tsx?$/.test(f) ? [p] : []; });
  const has = (m: unknown, key: string) => key.split('.').reduce<unknown>((n, p) => (n as Record<string, unknown> | undefined)?.[p], m) !== undefined;
  it('every literal t("…") key used by Sprint 3 code exists in en, fr and rw', () => {
    const files = ['src/features', 'src/app', 'src/pages'].flatMap(walk);
    const missing: string[] = [];
    for (const f of files) {
      for (const m of readFileSync(f, 'utf8').matchAll(/\bt\(\s*'([a-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)'/g)) {
        for (const [l, msgs] of Object.entries(messages)) if (!has(msgs, m[1]!)) missing.push(`${l}:${m[1]}`);
      }
    }
    expect(missing).toEqual([]);
  });
});
