import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import type { GroupRequest, Organisation } from '../src/features/fleet/common';
import { ImportSheet } from '../src/features/fleet/Import';
import { RequestBody } from '../src/features/fleet/Requests';
import { ShopRequestBody, type ShopRequest } from '../src/features/fleet/Shop';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';
import { safePath } from '../src/lib/push/paths';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, answer: unknown = {}) {
  const client = { GET: jest.fn(() => res([])), POST: jest.fn((_path: string, _init?: unknown) => res(answer)), PUT: jest.fn((_path: string, _init?: unknown) => res({})), DELETE: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { gcTime: 0 } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return client;
}

const device = { category_name: 'Laptops', brand: 'Dell', model_name: 'Latitude' };

it('checks a pasted sheet before anything is added', async () => {
  const client = await mount(<ImportSheet org={{ id: 'o1' } as Organisation} />, { dry_run: true, created: 1, total: 1, departments_added: [], errors: [] });
  await fireEvent.changeText(screen.getByTestId('import-text'), 'category\tbrand\nlaptop\tDell');
  await fireEvent.press(screen.getByTestId('import-check'));
  await waitFor(() => expect(screen.getByTestId('import-confirm')).toBeTruthy());
  expect(client.POST.mock.calls[0]![1]).toMatchObject({ body: { dry_run: true, rows: [{ category: 'laptop', brand: 'Dell' }] } });
});

it('lets the organisation confirm finished work but not cancel it', async () => {
  const request = {
    id: 'r1', title: 'Term repairs', note: '', status: 'awarded', expires_at: '2027-01-10T00:00:00Z', accepted_quote_id: null, quotes: [],
    lines: [{ id: 'l1', ...device, problem: 'No power', status: 'done', shop_note: '' }],
  } as unknown as GroupRequest;
  const onConfirm = jest.fn();
  await mount(<RequestBody request={request} write pending={false} onAward={jest.fn()} onConfirm={onConfirm} onCancel={jest.fn()} />);
  await fireEvent.press(screen.getByTestId('confirm-l1'));
  expect(onConfirm).toHaveBeenCalledWith('l1', true);
  expect(screen.queryByText('Cancel request')).toBeNull();
});

it('sends a shop price per device', async () => {
  const request = {
    id: 'r1', title: 'Term repairs', note: '', status: 'open', expires_at: '2027-01-10T00:00:00Z', organisation_kind: 'school', district_name: 'Gasabo',
    organisation_name: null, organisation_phone: null, my_quote: null,
    lines: [{ id: 'l1', ...device, problem: 'No power', status: 'pending' }, { id: 'l2', ...device, problem: 'Screen', status: 'pending' }],
  } as unknown as ShopRequest;
  const client = await mount(<ShopRequestBody businessId="b1" request={request} manage />);
  await fireEvent.changeText(screen.getByTestId('amount-l1'), '25,000');
  await fireEvent.press(screen.getByTestId('send-quote'));
  await waitFor(() => expect(client.PUT).toHaveBeenCalled());
  expect(client.PUT.mock.calls[0]![1]).toMatchObject({ body: { lines: [{ line_id: 'l1', amount: 25000 }, { line_id: 'l2', amount: null }] } });
});

it('opens fleet notices and pushes in the right place', () => {
  const params = { organization_id: 'o1', business_id: 'b1', request_id: 'r1' };
  expect(noticePath('fleet.shop_new', params)).toBe('/biz/b1/fleet/r1');
  expect(noticePath('fleet.quote_new', params)).toBe('/fleet/o1/requests/r1');
  expect(noticePath('fleet.invited', {})).toBe('/fleet');
  for (const path of ['/fleet', '/fleet/o1/requests/r1', '/biz/b1/fleet/r1']) expect(safePath(path)).toBe(path);
});
