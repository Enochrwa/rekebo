import { messages } from '@rekebo/i18n';
import { describe, expect, it } from 'vitest';
import { noticeHref, toMinutes, toTime } from '@/features/notifications/notices';
import { pollEvery } from '@/features/requests/customer-pages';
import { emptyDraft, isComplete, toBody } from '@/features/requests/submit';

const draft = { ...emptyDraft, categoryId: 'c', districtId: 'd', description: '  cracked screen here ', acceptTerms: true };

describe('request draft', () => {
  it('needs device, district, a real description and accepted terms', () => {
    expect(isComplete(draft)).toBe(true);
    for (const patch of [{ categoryId: '' }, { districtId: '' }, { description: 'short   ' }, { acceptTerms: false }]) {
      expect(isComplete({ ...draft, ...patch })).toBe(false);
    }
  });
  it('never opts anyone in or shares a number by default', () => {
    expect(toBody(draft, [])).toMatchObject({ notify_channels: [], share_phone: false, fault_code: null, description: 'cracked screen here' });
    expect(toBody({ ...draft, sms: true }, ['p']).notify_channels).toEqual(['sms']);
  });
});

describe('notices and polling', () => {
  it('links shop alerts to the shop and customer alerts to the request', () => {
    expect(noticeHref({ kind: 'request.new', params: { business_id: 'b', request_id: 'r' } })).toBe('/shop/b/requests/r');
    expect(noticeHref({ kind: 'request.received', params: { request_id: 'r' } })).toBe('/me/requests/r');
  });
  it('round-trips quiet hour times', () => {
    expect(toTime(1260)).toBe('21:00');
    expect(toMinutes('07:05')).toBe(425);
  });
  it('stops polling closed requests', () => {
    expect(pollEvery('open')).toBe(3000);
    expect(pollEvery('matched')).toBe(30000);
    expect(pollEvery('cancelled')).toBe(false);
  });
  it('has a label for every fault code the API can send', () => {
    const codes = ['screen_broken', 'battery', 'charging', 'water_damage', 'software', 'camera', 'sound', 'no_power', 'keyboard', 'slow', 'overheating', 'not_cooling', 'noise', 'leaking', 'paper_jam', 'print_quality', 'no_picture', 'no_sound', 'no_signal', 'installation', 'not_spinning', 'not_heating', 'low_output', 'other'];
    for (const locale of ['rw', 'en', 'fr'] as const) {
      expect(Object.keys(messages[locale].requests.faults).sort()).toEqual([...codes].sort());
    }
  });
});
