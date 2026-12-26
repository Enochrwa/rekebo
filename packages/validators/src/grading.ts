/** Condition grades A–D (ADR-0038). Mirrors the server rule so a seller sees the best grade their
 *  answers allow before saving; `fixtures/grading.json` keeps the two the same. */
export const LISTING_GRADES = ['a', 'b', 'c', 'd'] as const;
export type ListingGrade = (typeof LISTING_GRADES)[number];

export const CHECK_VALUES = {
  screen: ['flawless', 'light_marks', 'scratched', 'cracked', 'none'],
  body: ['flawless', 'light_marks', 'worn', 'damaged'],
  battery: ['good', 'fair', 'weak', 'unknown', 'none'],
  functions: ['all_work', 'minor_fault', 'major_fault'],
} as const;
export type CheckName = keyof typeof CHECK_VALUES;

export interface DeviceChecks {
  powers_on: boolean;
  screen: (typeof CHECK_VALUES.screen)[number];
  body: (typeof CHECK_VALUES.body)[number];
  battery: (typeof CHECK_VALUES.battery)[number];
  functions: (typeof CHECK_VALUES.functions)[number];
}

export const FRESH_CHECKS: DeviceChecks = {
  powers_on: true, screen: 'flawless', body: 'flawless', battery: 'good', functions: 'all_work',
};

const CEILING: { [K in CheckName]: Record<DeviceChecks[K], ListingGrade> } = {
  screen: { flawless: 'a', light_marks: 'b', scratched: 'c', cracked: 'd', none: 'a' },
  body: { flawless: 'a', light_marks: 'b', worn: 'c', damaged: 'd' },
  battery: { good: 'a', fair: 'b', weak: 'c', unknown: 'b', none: 'a' },
  functions: { all_work: 'a', minor_fault: 'c', major_fault: 'd' },
};

export function supportedGrade(c: DeviceChecks): ListingGrade {
  if (!c.powers_on) return 'd';
  const all = [CEILING.screen[c.screen], CEILING.body[c.body], CEILING.battery[c.battery], CEILING.functions[c.functions]];
  return all.sort()[all.length - 1]!;
}
