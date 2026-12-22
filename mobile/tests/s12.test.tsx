import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { canCurate, CurationScreen } from '../src/features/care/Curation';
import { GuidedCheck, Reminders } from '../src/features/care/Care';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn() }) }));
jest.mock('../src/features/shop/PhotoStrip', () => ({ PhotoStrip: () => null }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: Record<string, unknown>) {
  const POST = jest.fn((path: string, _init?: unknown) => res(routes[`POST ${path}`] ?? {}));
  const PUT = jest.fn((path: string, _init?: unknown) => res(routes[`PUT ${path}`] ?? {}));
  const client = { GET: jest.fn((path: string) => res(routes[path] ?? [])), POST, PUT };
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, state: { status: 'authenticated', user: { roles: [] } }, getState: () => ({ status: 'authenticated', user: { roles: [] } }), restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { POST, PUT };
}

it('sends the answers and shows the result as Reported', async () => {
  const { POST } = await mount(<GuidedCheck deviceId="d1" />, {
    '/v1/health-questions': [{ id: 'battery', answers: ['good', 'swollen'] }],
    'POST /v1/me/devices/{device_id}/health-checks': { id: 'h1', overall: 'act', findings: [{ code: 'battery_swollen', severity: 'act' }], truth_label: 'reported' },
  });
  await fireEvent.press(await screen.findByText('Swollen'));
  await fireEvent.press(screen.getByTestId('check-submit'));
  await screen.findByTestId('check-result');
  expect(screen.getByText('Reported')).toBeTruthy();
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ body: { answers: { battery: 'swollen' }, screenshot_media_id: null } });
});

it('keeps reminders off until the person switches one on', async () => {
  const off = { warranty: false, battery: false, battery_interval_days: 90, warranty_lead_days: 14 };
  const { PUT } = await mount(<Reminders />, { '/v1/me/reminder-preferences': off, 'PUT /v1/me/reminder-preferences': { ...off, battery: true } });
  await screen.findByTestId('reminders');
  expect(PUT).not.toHaveBeenCalled();
});

it('opens the device a reminder is about', () => {
  expect(noticePath('reminder.warranty_expiry', { device_id: 'd1' })).toBe('/devices/d1');
});

it('shows truth labels in the history through the shared component', () => {
  const source = readFileSync(join(__dirname, '../src/features/devices/Timeline.tsx'), 'utf8');
  expect(source).toContain('<TruthLabel');
});

it('shows a past check\'s private screenshot only when asked', async () => {
  await mount(<GuidedCheck deviceId="d1" />, {
    '/v1/me/devices/{device_id}/health-checks': [{ id: 'h1', overall: 'good', findings: [], truth_label: 'reported', screenshot_url: 'https://files.test/shot.webp' }],
  });
  const button = await screen.findByTestId('view-screenshot');
  expect(screen.queryByTestId('screenshot')).toBeNull();
  await fireEvent.press(button);
  expect(screen.getByTestId('screenshot').props['source']).toEqual({ uri: 'https://files.test/shot.webp' });
});

it('saves a new warranty lead time', async () => {
  const on = { warranty: true, battery: false, battery_interval_days: 90, warranty_lead_days: 14 };
  const { PUT } = await mount(<Reminders />, { '/v1/me/reminder-preferences': on, 'PUT /v1/me/reminder-preferences': { ...on, warranty_lead_days: 30 } });
  await fireEvent.changeText(await screen.findByLabelText('Days before the warranty ends'), '30');
  await fireEvent.press(screen.getByTestId('save-lead'));
  expect(PUT.mock.calls[0]?.[1]).toEqual({ body: { warranty_lead_days: 30 } });
});

it('publishes a model page from the phone', async () => {
  const { PUT } = await mount(<CurationScreen />, {
    '/v1/admin/device-models': [{ model_id: 'm1', category_id: 'c1', category: 'Phones', brand: 'Testco', name: 'One', status: 'none', profile: null }],
  });
  await fireEvent.press(await screen.findByTestId('model-m1'));
  await fireEvent.changeText(screen.getByLabelText('Specifications (one per line, Name: value)'), 'RAM: 4 GB');
  await fireEvent.press(screen.getByTestId('publish'));
  expect(PUT.mock.calls[0]?.[1]).toMatchObject({ body: { status: 'published', truth_label: 'estimated', specs: [{ label: 'RAM', value: '4 GB' }] } });
});

it('offers curation to curators only', () => {
  expect(canCurate(['moderator'])).toBe(true);
  expect(canCurate(['agent'])).toBe(false);
  expect(canCurate(undefined)).toBe(false);
});
