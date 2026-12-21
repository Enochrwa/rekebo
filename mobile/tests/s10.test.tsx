import { ApiError } from '@rekebo/api-client';
import { fireEvent, render, screen } from '@testing-library/react-native';
import * as fs from 'node:fs';
import * as path from 'node:path';
import { isConflict } from '@/lib/call';
import { EMPTY_CONFIG, flagsOf, updateAvailable, updateRequired } from '@/lib/client-config';
import { uploadPhoto } from '@/lib/media';
import { I18nProvider } from '@/lib/i18n';
import { ErrorBanner } from '@/ui';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-image-manipulator', () => ({
  SaveFormat: { JPEG: 'jpeg' },
  ImageManipulator: { manipulate: () => { throw new Error('no manipulator in tests'); } },
}));

const problem = (status: number, code: string) => new ApiError(status, { code, title: code, status } as never);

describe('client config (S10)', () => {
  it('shop mode and resumable uploads are on unless the server says false', () => {
    expect(flagsOf(null)).toMatchObject({ shopMode: true, resumableUploads: true });
    expect(flagsOf({ ...EMPTY_CONFIG, flags: { shop_mode: false } }).shopMode).toBe(false);
  });
  it('a newer store build is a nudge, an unsupported one is a block', () => {
    const cfg = { ...EMPTY_CONFIG, latest_version: { mobile: '1.4.0' } };
    expect(updateAvailable(cfg, '1.3.9')).toBe(true);
    expect(updateAvailable(cfg, '1.4.0')).toBe(false);
    expect(updateAvailable(null, '1.0.0')).toBe(false);
    const blocked = { ...cfg, min_supported_version: { mobile: '1.2.0' } };
    expect(updateRequired(blocked, '1.1.0')).toBe(true);
    expect(updateAvailable(blocked, '1.1.0')).toBe(false); // the blocking screen wins
  });
});

describe('conflict UX', () => {
  const wrap = (ui: React.ReactElement) => render(<I18nProvider initial="en">{ui}</I18nProvider>);
  it('recognises a stale-version problem', () => {
    expect(isConflict(problem(412, 'precondition.failed'))).toBe(true);
    expect(isConflict(problem(409, 'ticket.final'))).toBe(false);
  });
  it('offers to keep my edits or load theirs, and calls the right handler', async () => {
    const keep = jest.fn();
    const reload = jest.fn();
    await wrap(<ErrorBanner error={problem(412, 'precondition.failed')} onKeep={keep} onReload={reload} />);
    await fireEvent.press(screen.getByTestId('conflict-keep'));
    await fireEvent.press(screen.getByTestId('conflict-reload'));
    expect(keep).toHaveBeenCalledTimes(1);
    expect(reload).toHaveBeenCalledTimes(1);
  });
  it('an ordinary error is still just a message', async () => {
    await wrap(<ErrorBanner error={problem(404, 'ticket.not_found')} onReload={jest.fn()} />);
    expect(screen.queryByTestId('conflict')).toBeNull();
  });
});

describe('resumable photo upload', () => {
  const blob = { size: 1234, type: 'image/jpeg' };
  beforeEach(() => {
    (globalThis as { fetch: unknown }).fetch = jest.fn(async (url: string) =>
      url.startsWith('file:') ? { blob: async () => blob } : { ok: true, status: 200 });
  });
  const target = { id: 'm1', upload: { method: 'PUT', url: 'https://up/new', headers: {} } };
  const mk = (post: jest.Mock) => ({ client: { POST: post } }) as never;
  const ok = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });
  const fail = (status: number, code: string) =>
    Promise.resolve({ error: { code, title: code, status }, response: new Response(JSON.stringify({ code }), { status }) });
  const puts = () => (globalThis.fetch as jest.Mock).mock.calls.filter(([, o]) => o?.method === 'PUT');

  it('first try: create, remember the id, put, complete', async () => {
    const remember = jest.fn();
    const post = jest.fn((p: string) => (p === '/v1/media' ? ok(target) : ok({ id: 'm1' })));
    await expect(uploadPhoto(mk(post), 'file:///a.jpg', 'request_photo', 'image/jpeg', { remember })).resolves.toEqual({ id: 'm1' });
    expect(remember).toHaveBeenCalledWith('m1');
    expect(puts()).toHaveLength(1);
  });

  it('bytes had already arrived: complete only, no new upload', async () => {
    const post = jest.fn(() => ok({ id: 'm1' }));
    await uploadPhoto(mk(post), 'file:///a.jpg', 'request_photo', 'image/jpeg', { pendingId: 'm1', remember: jest.fn() });
    expect(post).toHaveBeenCalledTimes(1);
    expect(puts()).toHaveLength(0);
  });

  it('bytes missing: asks for a fresh URL for the SAME asset, puts, completes; creates nothing', async () => {
    let completes = 0;
    const post = jest.fn((p: string) => {
      if (p.endsWith('/complete')) { completes += 1; return completes === 1 ? fail(409, 'media.not_uploaded') : ok({ id: 'm1' }); }
      if (p.endsWith('/upload-target')) return ok(target);
      throw new Error(`unexpected ${p}`);
    });
    await expect(uploadPhoto(mk(post), 'file:///a.jpg', 'request_photo', 'image/jpeg', { pendingId: 'm1', remember: jest.fn() })).resolves.toEqual({ id: 'm1' });
    expect(post.mock.calls.map((c) => c[0])).not.toContain('/v1/media');
    expect(puts()).toHaveLength(1);
  });

  it('expired or unknown asset: starts a new upload', async () => {
    const remember = jest.fn();
    const post = jest.fn((p: string, o?: { params?: { path?: { media_id?: string } } }) => {
      if (p === '/v1/media') return ok({ ...target, id: 'm2' });
      if (p.endsWith('/complete')) return o?.params?.path?.media_id === 'old' ? fail(410, 'media.upload_expired') : ok({ id: 'm2' });
      throw new Error(`unexpected ${p}`);
    });
    await expect(uploadPhoto(mk(post), 'file:///a.jpg', 'request_photo', 'image/jpeg', { pendingId: 'old', remember })).resolves.toEqual({ id: 'm2' });
    expect(remember).toHaveBeenCalledWith('m2');
  });

  it('a rejected photo is not retried forever', async () => {
    const post = jest.fn(() => fail(422, 'media.invalid_image'));
    await expect(uploadPhoto(mk(post), 'file:///a.jpg', 'request_photo', 'image/jpeg', { pendingId: 'm1', remember: jest.fn() })).rejects.toBeInstanceOf(ApiError);
  });
});

describe('Sprint 9 wiring stays in place', () => {
  const read = (p: string) => fs.readFileSync(path.join(__dirname, '..', p), 'utf8');
  it('the push provider is mounted at the root and the pieces are used', () => {
    expect(read('app/_layout.tsx')).toContain('<PushProvider>');
    expect(read('app/(app)/(tabs)/account.tsx')).toContain('<PushSection />');
    expect(read('app/(app)/(tabs)/account.tsx')).toContain('unregisterPush(auth)');
    expect(read('src/features/requests/CustomerScreens.tsx')).toContain('<PushPromptCard />');
  });
  it('offline chat goes to the outbox and the list is reachable from home and account', () => {
    expect(read('src/features/conversations/ThreadScreen.tsx')).toContain('box.enqueue(CHAT_KIND');
    expect(read('app/(app)/(tabs)/index.tsx')).toContain("'/outbox'");
    expect(read('app/(app)/(tabs)/account.tsx')).toContain("'/outbox'");
  });
});
