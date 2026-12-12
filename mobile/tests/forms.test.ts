import { ApiError, NetworkError } from '@rekebo/api-client';
import { friendlyError, friendlyErrors } from '../src/lib/call';
import { CHECKLIST_KEYS, emptyPremises, premisesBody, validatePremises, type PremisesForm } from '../src/lib/premises';
import { cleanAnswers, parsePrice, previewTitle, slugify, validateAnswers, validatePrices, type TemplateField } from '../src/lib/templates';

const fields: TemplateField[] = [
  { key: 'brand', kind: 'select', required: true, label: 'Brand', options: ['Samsung', 'Tecno'] },
  { key: 'model', kind: 'text', required: true, label: 'Model', options: [] },
  { key: 'size', kind: 'text', required: false, label: 'Size', options: [] },
];

describe('template answers', () => {
  test('flags missing required, bad option and too long', () => {
    expect(validateAnswers(fields, {})).toEqual({ brand: 'required', model: 'required' });
    expect(validateAnswers(fields, { brand: 'Nokia', model: 'x'.repeat(61) })).toEqual({ brand: 'invalid_option', model: 'too_long' });
    expect(validateAnswers(fields, { brand: 'Tecno', model: 'Spark 10' })).toEqual({});
  });
  test('whitespace-only counts as empty; unknown keys are dropped when sending', () => {
    expect(validateAnswers(fields, { brand: 'Tecno', model: '   ' })).toEqual({ model: 'required' });
    expect(cleanAnswers(fields, { brand: ' Tecno ', model: 'Spark  10', extra: 'nope', size: '' })).toEqual({ brand: 'Tecno', model: 'Spark 10' });
  });
  test('title preview fills placeholders and tidies empty ones', () => {
    expect(previewTitle('{brand} {model} screen ({size})', { brand: 'Tecno', model: 'Spark 10' })).toBe('Tecno Spark 10 screen');
    expect(previewTitle('{brand} {model} screen ({size})', { brand: 'Tecno', model: 'Spark 10', size: '6.5in' })).toBe('Tecno Spark 10 screen (6.5in)');
  });
});

describe('prices', () => {
  test('parses hand-typed francs', () => {
    expect(parsePrice('5 000')).toBe(5000);
    expect(parsePrice('5,000')).toBe(5000);
    expect(parsePrice('')).toBeNull();
    expect(parsePrice('12a')).toBeNaN();
  });
  test('mirrors the server price rules', () => {
    expect(validatePrices('', '').problems).toEqual({});
    expect(validatePrices('', '500').problems).toEqual({ price_min: 'min_required' });
    expect(validatePrices('900', '500').problems).toEqual({ price_max: 'max_below_min' });
    expect(validatePrices('x', '').problems).toEqual({ price_min: 'not_a_number' });
    expect(validatePrices('500', '900')).toMatchObject({ price_min: 500, price_max: 900 });
  });
  test('slug suggestion', () => {
    expect(slugify('Kigali Phone Fix!')).toBe('kigali-phone-fix');
    expect(slugify('Café Ubuntu — Remera')).toBe('cafe-ubuntu-remera');
  });
});

describe('premises form', () => {
  const ready = (): PremisesForm => ({
    ...emptyPremises(),
    checklist: Object.fromEntries(CHECKLIST_KEYS.map((k) => [k, true])) as PremisesForm['checklist'],
    consent: true,
    photoIds: ['a', 'b', 'c'],
    position: { lat: -1.95, lng: 30.06 },
  });
  test('has exactly the five server checklist keys', () => {
    expect([...CHECKLIST_KEYS]).toEqual(['signage_visible', 'address_matches', 'equipment_present', 'owner_present', 'open_for_business']);
  });
  test('a complete pass is valid', () => {
    expect(validatePremises(ready())).toEqual([]);
  });
  test('pass needs 3 distinct photos, consent, all checks and a GPS fix', () => {
    expect(validatePremises({ ...ready(), photoIds: ['a', 'b'] })).toEqual(['photos']);
    expect(validatePremises({ ...ready(), photoIds: ['a', 'a', 'b'] })).toEqual(['photos']);
    expect(validatePremises({ ...ready(), consent: false })).toEqual(['consent']);
    expect(validatePremises({ ...ready(), position: null })).toEqual(['position']);
    const f = ready();
    f.checklist.owner_present = false;
    expect(validatePremises(f)).toEqual(['checklist']);
  });
  test('fail / follow_up only need a position', () => {
    expect(validatePremises({ ...emptyPremises(), result: 'fail', position: { lat: 1, lng: 1 } })).toEqual([]);
    expect(validatePremises({ ...emptyPremises(), result: 'follow_up' })).toEqual(['position']);
  });
  test('request body', () => {
    expect(premisesBody({ ...ready(), notes: '  ok ' })).toMatchObject({ owner_consented: true, visit_lat: -1.95, visit_lng: 30.06, result: 'pass', notes: 'ok', photo_media_ids: ['a', 'b', 'c'] });
    expect(() => premisesBody({ ...ready(), position: null })).toThrow();
  });
});

describe('friendly errors', () => {
  const problem = (code: string, status: number, body: Record<string, unknown> = {}) => new ApiError(status, code, { code, ...body });
  test('server premises failure codes become one friendly line each', () => {
    const e = problem('validation.failed', 422, {
      errors: ['premises.too_far', 'premises.photos_missing', 'premises.consent_missing', 'premises.checklist_failed', 'premises.no_pin'].map((code) => ({ field: 'result', code })),
    });
    expect(friendlyErrors(e).map((m) => m.key)).toEqual([
      'mobile.premises.failures.tooFar',
      'mobile.premises.failures.photosMissing',
      'mobile.premises.failures.consentMissing',
      'mobile.premises.failures.checklistFailed',
      'mobile.premises.failures.noPin',
    ]);
  });
  test('plan limits, network and unknown errors', () => {
    expect(friendlyError(problem('entitlement.limit_reached', 403, { limit: 100 }))).toEqual({ key: 'mobile.errors.planLimit', values: { limit: 100 } });
    expect(friendlyError(new NetworkError())).toEqual({ key: 'mobile.errors.network' });
    expect(friendlyError(problem('weird', 500)).key).toBe('mobile.errors.server');
    expect(friendlyError(new Error('x')).key).toBe('errors.generic');
  });
  test('price validation problems from the catalogue API', () => {
    const e = problem('validation.failed', 422, { errors: [{ field: 'price_max', code: 'price.max_below_min' }] });
    expect(friendlyError(e).key).toBe('mobile.errors.fields.priceMaxBelowMin');
  });
});
