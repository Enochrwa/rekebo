import { messages, translate } from '@rekebo/i18n';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { noticeHref } from '@/features/notifications/notices';
import { ShopCard, type ShopTradeIn } from '@/features/tradein/shop';
import { ValueSummary, type DeviceValue } from '@/features/tradein/value';
import { fakeManager, ok, renderWith } from './helpers';

afterEach(cleanup);

const t = (key: string, values?: Record<string, string | number>) => translate(messages.en, key, values);
const value = (over: Partial<DeviceValue>): DeviceValue => ({
  state: 'ok', truth_label: 'estimated', method: 'value-v1', as_of: '2027-03-01', grade: 'b', currency: 'RWF',
  resale: { low: 90_000, mid: 100_000, high: 110_000, confidence: 'low', observations: 3, shops: 2, sales: 0, same_grade: false },
  trade_in: null, history: [], minimum_observations: 3, ...over,
});
const show = (v: DeviceValue) => render(<NextIntlClientProvider locale="en" messages={messages.en}><ValueSummary value={v} t={t} /></NextIntlClientProvider>);

describe('device value', () => {
  it('always says how sure it is, on what evidence and when', () => {
    show(value({}));
    expect(screen.getByText('Low confidence')).toBeTruthy();
    expect(screen.getByText('3 prices from 2 shops, 0 of them paid')).toBeTruthy();
    expect(screen.getByText('As of 2027-03-01')).toBeTruthy();
    expect(screen.getByText(/all conditions are included/)).toBeTruthy();
  });

  it('shows no number when there is not enough to go on', () => {
    show(value({ state: 'not_enough_data', resale: null }));
    expect(screen.getByText(/rather than guess/)).toBeTruthy();
    expect(screen.queryByText(/RWF/)).toBeNull();
  });
});

const trade = (over: Partial<ShopTradeIn>): ShopTradeIn => ({
  id: 't1', status: 'accepted', district_name: 'Gasabo', note: '', target: null, offer_count: 1,
  device: { category_name: 'Phones', model_name: null, device_model_id: null, grade: 'b', truth_label: 'reported', checks: { powers_on: true, screen: 'flawless', body: 'light_marks', battery: 'good', functions: 'all_work' } },
  my_offer: { amount: 50_000, currency: 'RWF', note: '', status: 'accepted', revised_amount: null },
  created_at: '2027-03-01T08:00:00Z', expires_at: '2027-03-08T08:00:00Z', received_device_id: null, ...over,
});
const card = (x: ShopTradeIn) => {
  const manager = fakeManager(() => ok({}));
  renderWith(<ul><ShopCard businessId="b1" trade={x} manage onChanged={vi.fn()} /></ul>, manager);
};

describe('shop trade-in card', () => {
  it('asks for the hand-over code once the offer is accepted', async () => {
    card(trade({}));
    await waitFor(() => expect(screen.getByLabelText('Owner’s hand-over code')).toBeTruthy());
  });

  it('holds the hand-over while a new amount waits for the owner', () => {
    card(trade({ my_offer: { amount: 50_000, currency: 'RWF', note: '', status: 'accepted', revised_amount: 40_000 } }));
    expect(screen.queryByLabelText('Owner’s hand-over code')).toBeNull();
  });

  it('offers to resell a device that was received', () => {
    card(trade({ status: 'completed', received_device_id: 'd9' }));
    expect(screen.getByRole('link', { name: 'List it for sale' }).getAttribute('href')).toBe('/shop/b1/sell?device=d9');
  });
});

describe('trade-in notices', () => {
  it('open the right side', () => {
    expect(noticeHref({ kind: 'tradein.shop_new', params: { business_id: 'b1', trade_in_id: 't1' } })).toBe('/shop/b1/trade-ins');
    expect(noticeHref({ kind: 'tradein.offer', params: { trade_in_id: 't1' } })).toBe('/me/trade-ins/t1');
  });
});
