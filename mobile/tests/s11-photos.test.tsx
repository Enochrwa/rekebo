import type { AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { AuthProvider } from '../src/auth/auth-provider';
import { PhotoStrip } from '../src/features/shop/PhotoStrip';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('../src/lib/device', () => ({
  takePhoto: jest.fn(async () => ({ ok: true, photo: { uri: 'file:///a.jpg', mime: 'image/jpeg' } })),
  pickPhoto: jest.fn(),
}));
const mockUpload = jest.fn();
jest.mock('../src/lib/media', () => ({ uploadPhoto: (...a: unknown[]) => mockUpload(...a) }));

describe('a photo that did not finish uploading (S10 follow-up)', () => {
  it('is kept, and "try again" resumes the same asset instead of retaking the picture', async () => {
    const seen: (string | undefined)[] = [];
    mockUpload
      .mockImplementationOnce(async (_a, _u, _p, _m, resume) => { seen.push(resume.pendingId); await resume.remember('asset-1'); throw new Error('network'); })
      .mockImplementationOnce(async (_a, _u, _p, _m, resume) => { seen.push(resume.pendingId); return { id: 'asset-1' }; });
    const onChange = jest.fn();
    const qc = new QueryClient();
    const auth = { getState: () => ({ status: 'authenticated', user: { id: 'u', roles: [] } }), subscribe: () => () => undefined, client: {} } as unknown as AuthManager;
    await render(
      <I18nProvider initial="en"><QueryClientProvider client={qc}><AuthProvider manager={auth}>
        <PhotoStrip photos={[]} onChange={onChange} purpose="evidence" max={3} label="Photos" cameraOnly />
      </AuthProvider></QueryClientProvider></I18nProvider>,
    );
    await fireEvent.press(screen.getByTestId('photo-take'));
    await fireEvent.press(await screen.findByTestId('photo-retry'));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith([{ id: 'asset-1', uri: 'file:///a.jpg' }]));
    expect(seen).toEqual([undefined, 'asset-1']);
    expect(screen.queryByTestId('photo-retry')).toBeNull();
    qc.clear();
  });
});

import { messages, translate } from '@rekebo/i18n';
import { CHAT_KIND, REQUEST_KIND } from '../src/lib/outbox-handlers';

describe('outbox labels (S10 follow-up)', () => {
  it('every outbox kind has a label the dotted-path lookup can reach (not the raw key)', () => {
    for (const kind of [REQUEST_KIND, CHAT_KIND]) {
      const key = `outbox.kind.${kind.replace('.', '_')}`;
      expect(translate(messages.en, key)).not.toBe(key);
    }
  });
});
