import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { NoticeList, noticeHref } from '@/features/notifications/notices';
import { AdminSuppliers } from '@/features/parts/admin-suppliers';
import { PartsRadar } from '@/features/parts/radar';
import { SupplierDesk } from '@/features/parts/supplier';
import { fakeManager, ok, renderWith } from './helpers';

const found = {
  id: 'p1', category_name: 'Screens', title: 'A14 display', brand: null, part_grade: 'oem', price: 18000, currency: 'RWF', stock_qty: 3, warranty_days: 30,
  last_confirmed_at: new Date().toISOString(), freshness: 'fresh', models: [{ id: 'm1', name: 'Samsung Galaxy A14' }], reported: 0,
  supplier: { business_id: 's1', slug: 'kigali-parts', name: 'Kigali Parts', verification_tier: 'verified', area_name: 'Nyarugenge', contact_phone: '+250788000000', whatsapp_phone: null, delivers: true, delivery_note: '', distance_m: 2400 },
};
const part = { ...found, category_id: 'c1', sku: 'A14', reports: ['out_of_stock'] };

const manager = (routes: Record<string, unknown>) => {
  const m = fakeManager({}, { status: 'authenticated' });
  m.client.GET.mockImplementation(async (path: string) => ok(path in routes ? routes[path] : []));
  return m;
};

describe('Parts Radar (S14)', () => {
  it('finds a part by name and offers to call the supplier', async () => {
    const m = manager({ '/v1/businesses/{business_id}/parts-search': { items: [found], next_cursor: null } });
    renderWith(<PartsRadar businessId="b1" />, m);
    expect(screen.getByRole('button', { name: 'Search' }).hasAttribute('disabled')).toBe(true);
    await userEvent.type(screen.getByLabelText('Or search by name'), 'A14');
    await userEvent.click(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByText('Kigali Parts')).toBeTruthy();
    expect(screen.getByText(/2\.4 km away/)).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Call' }).getAttribute('href')).toBe('tel:+250788000000');
    expect(screen.getByRole('link', { name: 'WhatsApp' }).getAttribute('href')).toContain('https://wa.me/250788000000');
  });

  it('reports a wrong listing', async () => {
    const m = manager({ '/v1/businesses/{business_id}/parts-search': { items: [found], next_cursor: null } });
    m.client.POST.mockImplementation(async () => ok(undefined));
    renderWith(<PartsRadar businessId="b1" />, m);
    await userEvent.type(screen.getByLabelText('Or search by name'), 'A14');
    await userEvent.click(screen.getByRole('button', { name: 'Search' }));
    await userEvent.click(await screen.findByText('Is something wrong?'));
    await userEvent.click(screen.getByRole('button', { name: 'Not in stock' }));
    const [path, init] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/businesses/{business_id}/parts-search/{part_id}/report');
    expect(init.body).toEqual({ reason: 'out_of_stock' });
  });

  it('lets a supplier confirm a reported part', async () => {
    const m = manager({
      '/v1/businesses/{business_id}': { my_role: 'owner' },
      '/v1/businesses/{business_id}/supplier': { status: 'approved', about: 'Screens in town', delivers: false, delivery_note: '', reason: null },
      '/v1/businesses/{business_id}/parts': { items: [part], next_cursor: null },
      '/v1/businesses/{business_id}/parts-demand': [{ model: { id: 'm2', name: 'Itel A70' }, category_id: null, category_name: null, shops: 4 }],
    });
    m.client.POST.mockImplementation(async () => ok(part));
    renderWith(<SupplierDesk businessId="b1" />, m);
    expect(await screen.findByText('Reported: Not in stock')).toBeTruthy();
    expect(await screen.findByText('4 shop(s)')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Still correct' }));
    const [path] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/businesses/{business_id}/parts/{part_id}/confirm');
  });

  it('shows the lines of a pasted list that cannot be imported', async () => {
    const m = manager({
      '/v1/businesses/{business_id}': { my_role: 'owner' },
      '/v1/businesses/{business_id}/supplier': { status: 'pending', about: 'Screens in town', delivers: false, delivery_note: '' },
      '/v1/businesses/{business_id}/parts': { items: [], next_cursor: null },
    });
    renderWith(<SupplierDesk businessId="b1" />, m);
    await userEvent.click(await screen.findByText('Paste a price list'));
    await userEvent.type(screen.getByLabelText('Price list'), 'Battery;abc;1{enter}Battery B;100;1{enter}Bad;x;1');
    expect(await screen.findByText(/Line 3/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Import' }).hasAttribute('disabled')).toBe(true);
  });

  it('needs a reason before staff can refuse a supplier', async () => {
    const row = { id: 'a1', business_id: 's1', business_name: 'Kigali Parts', slug: 'kigali-parts', verification_tier: 'basic', contact_phone: null, status: 'pending', about: 'We sell screens', delivers: false, delivery_note: '' };
    const m = manager({ '/v1/admin/suppliers': { items: [row], next_cursor: null } });
    m.client.POST.mockImplementation(async () => ok({ ...row, status: 'rejected' }));
    renderWith(<AdminSuppliers />, m);
    const card = (await screen.findByText('Kigali Parts')).closest('li')!;
    const reject = within(card).getByRole('button', { name: 'Reject' });
    expect(reject.hasAttribute('disabled')).toBe(true);
    await userEvent.selectOptions(within(card).getByRole('combobox'), 'incomplete');
    await userEvent.click(reject);
    expect(m.client.POST.mock.calls[0]![1].body).toEqual({ action: 'reject', reason: 'incomplete' });
  });

  it('fills the date and target of billing notices', async () => {
    const note = (id: string, kind: string, params: Record<string, unknown>) => ({ id, kind, params, read: true, created_at: '2026-12-23T00:00:00Z' });
    const m = manager({
      '/v1/me/notifications': { items: [note('1', 'billing.pilot_ending', { business_id: 'b1', date: '2027-01-15' }), note('2', 'billing.proof_credit', { business_id: 'b1', count: 1, target: 3 })], unread: 0, next_cursor: null },
    });
    renderWith(<NoticeList />, m);
    expect(await screen.findByText(/The pilot plan ends on .*2027/)).toBeTruthy();
    expect(screen.getByText('Free month: 1 of 3 enquiries arrived')).toBeTruthy();
    expect(noticeHref({ kind: 'parts.confirm_due', params: { business_id: 'b1' } })).toBe('/shop/b1/supplier');
  });
});
