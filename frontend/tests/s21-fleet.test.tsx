import { messages, translate } from '@rekebo/i18n';
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ImportReport } from '@/features/fleet/import';
import { RequestBody } from '@/features/fleet/requests';
import { ShopRequestBody, type ShopRequest } from '@/features/fleet/shop';
import type { GroupRequest } from '@/features/fleet/common';
import { navEntries } from '@/features/nav/app-nav';
import { noticeHref } from '@/features/notifications/notices';
import { fakeManager, ok, renderWith } from './helpers';

afterEach(cleanup);

const t = (key: string, values?: Record<string, string | number>) => translate(messages.en, key, values);
const device = { category_name: 'Laptops', brand: 'Dell', model_name: 'Latitude' };

const request = (status: 'pending' | 'done'): GroupRequest =>
  ({
    id: 'r1', title: 'Term repairs', note: '', status: 'awarded', expires_at: '2027-01-10T00:00:00Z', accepted_quote_id: 'q1',
    lines: [{ id: 'l1', ...device, problem: 'No power', status, shop_note: '' }],
    quotes: [{ id: 'q1', total: 30_000, currency: 'RWF', days: 5, warranty_days: 30, note: '', status: 'accepted', priced_devices: 1, lines: [{ line_id: 'l1', amount: 30_000 }], shop: { name: 'Fix Hub', slug: 'fix-hub', contact_phone: '+250788000000' } }],
  }) as unknown as GroupRequest;

const body = (r: GroupRequest, write: boolean, onConfirm = vi.fn()) =>
  renderWith(<RequestBody request={r} write={write} pending={false} onAward={vi.fn()} onConfirm={onConfirm} onCancel={vi.fn()} />, fakeManager());

describe('organisation request', () => {
  it('asks the organisation to confirm finished work, and stops offering cancel', () => {
    const onConfirm = vi.fn();
    body(request('done'), true, onConfirm);
    fireEvent.click(screen.getByRole('button', { name: t('fleet.requests.confirmWork') }));
    expect(onConfirm).toHaveBeenCalledWith('l1', true);
    expect(screen.queryByRole('button', { name: t('fleet.requests.cancel') })).toBeNull();
  });

  it('shows a viewer the work without any action', () => {
    body(request('done'), false);
    expect(screen.queryByRole('button')).toBeNull();
  });
});

const shop = (over: Partial<ShopRequest>): ShopRequest =>
  ({
    id: 'r1', title: 'Term repairs', note: '', status: 'open', expires_at: '2027-01-10T00:00:00Z', organisation_kind: 'school', district_name: 'Gasabo',
    organisation_name: null, organisation_phone: null, my_quote: null,
    lines: [{ id: 'l1', ...device, problem: 'No power', status: 'pending' }, { id: 'l2', ...device, problem: 'Screen', status: 'pending' }],
    ...over,
  }) as unknown as ShopRequest;

describe('shop group quote', () => {
  it('sends a price per device, leaving the unpriced ones empty', async () => {
    const manager = fakeManager();
    manager.client.PUT.mockResolvedValue(ok({}));
    renderWith(<ShopRequestBody businessId="b1" request={shop({})} manage />, manager);
    const send = screen.getByRole('button', { name: t('fleet.shop.send') }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    fireEvent.change(screen.getAllByLabelText(t('fleet.shop.amount'))[0]!, { target: { value: '25,000' } });
    fireEvent.click(send);
    await waitFor(() => expect(manager.client.PUT).toHaveBeenCalled());
    expect(manager.client.PUT.mock.calls[0]![1].body.lines).toEqual([{ line_id: 'l1', amount: 25_000 }, { line_id: 'l2', amount: null }]);
  });

  it('gives staff who cannot price no quote form', () => {
    renderWith(<ShopRequestBody businessId="b1" request={shop({})} manage={false} />, fakeManager());
    expect(screen.queryByLabelText(t('fleet.shop.amount'))).toBeNull();
  });
});

describe('import check', () => {
  it('offers to add only the good rows when some are wrong', () => {
    const onImport = vi.fn();
    renderWith(<ImportReport result={{ dry_run: true, created: 2, total: 3, departments_added: [], errors: [{ row: 3, field: 'category', code: 'validation_error' }] }} pending={false} onImport={onImport} />, fakeManager());
    fireEvent.click(screen.getByRole('button', { name: t('fleet.import.confirmValid', { count: 2 }) }));
    expect(onImport).toHaveBeenCalledWith(true);
  });
});

describe('fleet entry points', () => {
  it('are offered to signed-in people only', () => {
    expect(navEntries(['customer'], true, 0).map((e) => e.key)).toContain('fleet');
    expect(navEntries(null, false, 0).map((e) => e.key)).not.toContain('fleet');
  });

  it('open the right side from a notice', () => {
    const params = { organization_id: 'o1', business_id: 'b1', request_id: 'r1' };
    expect(noticeHref({ kind: 'fleet.shop_new', params })).toBe('/shop/b1/fleet/r1');
    expect(noticeHref({ kind: 'fleet.quote_new', params })).toBe('/fleet/o1/requests/r1');
    expect(noticeHref({ kind: 'fleet.invited', params: {} })).toBe('/fleet');
  });
});
