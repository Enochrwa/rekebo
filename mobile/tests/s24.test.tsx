import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { ThisPhoneScreen } from '../src/features/care/ThisPhone';
import { VoicePanel } from '../src/features/requests/VoicePanel';
import { flagsOf } from '../src/lib/client-config';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-file-system', () => ({ File: jest.fn() }));
jest.mock('expo-device', () => ({ brand: 'Tecno', modelName: 'Spark', osName: 'Android', osVersion: '13', totalMemory: 4 * 1024 ** 3, deviceYearClass: null }));
jest.mock('expo-audio', () => ({
  AudioQuality: { LOW: 32 }, IOSOutputFormat: { MPEG4AAC: 'aac ' },
  useAudioRecorder: () => ({}), requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: false })), setAudioModeAsync: jest.fn(),
}));
jest.mock('../src/lib/client-config', () => {
  const real = jest.requireActual('../src/lib/client-config');
  return { ...real, useFlags: () => ({ ...real.flagsOf(null), voice: true }) };
});

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });
const status = { enabled: true, consent_granted: true, consent_version: 1, remaining_today: 3, max_seconds: 30, max_bytes: 1 };

async function mount(ui: ReactElement, answer: unknown) {
  const client = { GET: jest.fn(() => res(answer)), POST: jest.fn(), PUT: jest.fn((_p: string, _i?: unknown) => res([])) };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
      <I18nProvider><AuthProvider manager={auth}>{ui}</AuthProvider></I18nProvider>
    </QueryClientProvider>,
  );
  return client;
}

it('keeps voice and the phone probe off unless the server says so', () => {
  expect(flagsOf(null)).toMatchObject({ voice: false, companionProbe: false });
});

it('asks for consent before recording', async () => {
  const client = await mount(<VoicePanel onHeard={jest.fn()} />, { ...status, consent_granted: false });
  await fireEvent.press(await screen.findByTestId('voice-allow'));
  expect(screen.queryByTestId('voice-record')).toBeNull();
  await waitFor(() => expect(client.PUT).toHaveBeenCalled());
});

it('records nothing and sends nothing when the microphone is refused', async () => {
  const client = await mount(<VoicePanel onHeard={jest.fn()} />, status);
  await fireEvent.press(await screen.findByTestId('voice-record'));
  expect(await screen.findByText('Allow the microphone to record, or type below.')).toBeTruthy();
  expect(client.POST).not.toHaveBeenCalled();
});

it('shows what the phone says without calling the server', async () => {
  const client = await mount(<ThisPhoneScreen />, {});
  expect(screen.getByText('Memory: 4.0 GB')).toBeTruthy();
  expect(client.GET).not.toHaveBeenCalled();
});
