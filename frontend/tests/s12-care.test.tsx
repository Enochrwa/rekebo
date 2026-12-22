import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseLines, parseSpecs, toBody, toForm, emptyForm } from '@/features/care/curation-lib';
import { noticeHref } from '@/features/notifications/notices';

const files = (dir: string): string[] =>
  readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? files(p) : p.endsWith('.tsx') ? [p] : [];
  });

describe('Truth Labels (S12-02)', () => {
  it('are only ever shown through the TruthLabel component', () => {
    // curation.tsx is the form that SETS a label; it shows no claim.
    const offenders = files(join(__dirname, '../src')).filter((file) => !file.endsWith('care/curation.tsx')).filter((file) => {
      const source = readFileSync(file, 'utf8');
      const shows = /truth_label|passport\.truth\./.test(source);
      return shows && !source.includes('<TruthLabel');
    });
    expect(offenders).toEqual([]);
  });
});

describe('model curation', () => {
  it('reads one entry per line in three languages', () => {
    expect(parseLines('Good camera / Bon appareil\n\nSlow')).toEqual([
      { en: 'Good camera', fr: 'Bon appareil', rw: '' },
      { en: 'Slow', fr: '', rw: '' },
    ]);
    expect(parseSpecs('Battery: 5000 mAh\nnonsense\n: x')).toEqual([{ label: 'Battery', value: '5000 mAh' }]);
  });
  it('round-trips a form', () => {
    const body = toBody({ ...emptyForm(), specs: 'RAM: 4 GB', care_tips: 'Keep dry', release_year: '2024' }, 'draft');
    expect(toBody(toForm(body), 'draft')).toEqual(body);
  });
});

it('opens the device a reminder is about', () => {
  expect(noticeHref({ kind: 'reminder.battery_check', params: { device_id: 'd1' } })).toBe('/me/devices/d1');
});
