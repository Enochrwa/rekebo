import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { noticePath } from '../src/features/requests/model';
import { QuoteBuilderScreen } from '../src/features/quotes/BuilderScreen';
import { CompareSection } from '../src/features/quotes/CompareSection';
import { qrRows } from '../src/features/quotes/QrCode';
import { draftProblem, duration, emptyQuote, money, newLine, quoteTotal, toBody } from '../src/features/quotes/model';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown, headers: Record<string, string> = {}) => Promise.resolve({ data, response: new Response(null, { status: 200, headers }) });
const shop = { business_id: 'b1', name: 'Mugisha Repair', slug: 'm', verification_tier: 'basic', distance_m: 900, contact_phone: null, whatsapp_phone: null, approved_quotes_12m: 2 };
const quote = (over: Record<string, unknown> = {}) => ({
  id: 'q1', request_id: 'r1', status: 'sent', shop, currency: 'RWF', total_amount: 35000, warranty_days: 30, turnaround_hours: 24,
  valid_until: '2027-01-01T00:00:00Z', note: null, sent_at: 'x', etag: '"habc"', badges: ['lowest_price'], snapshot: null,
  part_quality: { grade: 'oem', rank: 5 }, lines: [],
  ...over,
});

function renderWith(client: unknown, ui: ReactElement) {
  const auth = { getState: () => ({ status: 'authenticated', user: null, offline: false }), subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { gcTime: Infinity } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}><AuthProvider manager={auth}>{ui}</AuthProvider></QueryClientProvider>
    </I18nProvider>,
  );
}

test('draft maths, validation and the API body', () => {
  const d = emptyQuote();
  expect(draftProblem(d)).toBe('needLine');
  d.lines = [{ ...newLine('labour'), description: 'Labour', quantity: '2', unit: '5000' }, { ...newLine('part'), description: 'Screen', unit: '30000' }];
  expect(quoteTotal(d)).toBe(40000);
  expect(draftProblem(d)).toBe('needGrade');
  d.lines[1]!.grade = 'oem';
  expect(draftProblem(d)).toBeNull();
  expect(toBody(d).lines[1]).toMatchObject({ part_grade: 'oem', unit_amount: 30000 });
  expect(money(35000)).toBe('35,000 RWF');
  expect(duration(72)).toEqual({ unit: 'days', n: 3 });
});

test('quote alerts open the right place', () => {
  expect(noticePath('quote.approved', { business_id: 'b' })).toBe('/biz/b/quotes');
  expect(noticePath('quote.received', { request_id: 'r' })).toBe('/requests/r');
});

test('the customer compares and approves the exact version they saw', async () => {
  const approved = { request_id: 'r1', request_status: 'approved', approved_quote_id: 'q1', quotes: [quote({ status: 'approved', snapshot: { approved_at: 'x', sha256: 'ab'.repeat(32) } })] };
  const client = {
    GET: jest.fn(() => res({ request_id: 'r1', request_status: 'matched', approved_quote_id: null, quotes: [quote(), quote({ id: 'q2', total_amount: 50000, badges: ['best_parts'], etag: '"hxyz"', shop: { ...shop, name: 'Kamali' } })] })),
    POST: jest.fn(() => res(approved)),
  };
  await renderWith(client, <CompareSection requestId="r1" enabled />);
  expect(await screen.findByText('Mugisha Repair')).toBeTruthy();
  expect(screen.getByText('Lowest price')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('approve-q1'));
  await fireEvent.press(await screen.findByTestId('confirm-approve'));
  await waitFor(() => expect(screen.getByText('You approved this quote')).toBeTruthy());
  const [path, init] = client.POST.mock.calls[0] as unknown as [string, { params: { header: Record<string, string> } }];
  expect(path).toBe('/v1/quotes/{quote_id}/approve');
  expect(init.params.header['If-Match']).toBe('"habc"');
  expect(init.params.header['Idempotency-Key']).toBeTruthy();
});

test('the shop saves a draft, then sends it with the ETag it received', async () => {
  const saved = { id: 'q9', request_id: 'r1', status: 'draft', lines: [], etag: '"r1"' };
  const client = {
    GET: jest.fn((path: string) => {
      if (path.endsWith('/requests/{request_id}')) return res({ category_name: 'Phones', district_name: 'Gasabo', description: 'cracked' });
      if (path.endsWith('/quote-suggestions')) return res([]);
      return res({ items: [], next_cursor: null });
    }),
    POST: jest.fn((path: string) => (path.endsWith('/send') ? res({ ...saved, status: 'sent' }) : res(saved, { ETag: '"r1"' }))),
  };
  await renderWith(client, <QuoteBuilderScreen businessId="b1" requestId="r1" />);
  await fireEvent.changeText(await screen.findByLabelText('What'), 'Fit new screen');
  await fireEvent.changeText(screen.getByLabelText('Price each (RWF)'), '5000');
  await fireEvent.press(screen.getByTestId('send-quote'));
  await fireEvent.press(await screen.findByTestId('confirm-send'));
  await waitFor(() => expect(client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/quotes/{quote_id}/send', expect.anything()));
  const send = client.POST.mock.calls.find((c) => String(c[0]).endsWith('/send')) as unknown as [string, { params: { header: Record<string, string> } }];
  expect(send[1].params.header['If-Match']).toBe('"r1"');
});

test('the walk-in QR code has the finder pattern and covers every module', () => {
  const { size, rows } = qrRows('https://rekebo.rw/track/ABCDEFGH2345-0123456789abcdef0123456789abcdef');
  expect(rows).toHaveLength(size);
  for (const runs of rows) expect(runs.reduce((n, r) => n + r.length, 0)).toBe(size);
  // every QR starts with a 7-module finder square in the top-left corner
  expect(rows[0]![0]).toEqual({ dark: true, length: 7 });
});
