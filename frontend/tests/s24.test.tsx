import messagesEn from '@rekebo/i18n/messages/en.json';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { VoicePanel } from '@/features/requests/voice-panel';
import { problemRef } from '@/lib/api-errors';
import { apiError, fakeManager, ok, renderWith } from './helpers';

const status = (over: object = {}) => ({
  enabled: true, consent_granted: false, consent_version: 1, remaining_today: 3,
  max_seconds: 30, max_bytes: 700000, ...over,
});

describe('S24 voice panel', () => {
  it('shows nothing while voice is switched off', async () => {
    const auth = fakeManager();
    auth.client.GET.mockResolvedValue(ok(status({ enabled: false })));
    renderWith(<VoicePanel onHeard={vi.fn()} />, auth);
    await waitFor(() => expect(auth.client.GET).toHaveBeenCalled());
    expect(screen.queryByText(messagesEn.voice.title)).toBeNull();
  });

  it('asks for consent before offering to record', async () => {
    const auth = fakeManager();
    auth.client.GET.mockResolvedValue(ok(status()));
    auth.client.PUT.mockResolvedValue(ok([]));
    renderWith(<VoicePanel onHeard={vi.fn()} />, auth);
    await userEvent.click(await screen.findByRole('button', { name: messagesEn.voice.allow }));
    expect(screen.queryByRole('button', { name: messagesEn.voice.record })).toBeNull();
    expect(auth.client.PUT).toHaveBeenCalledWith('/v1/me/consents', {
      body: { items: [{ purpose: 'voice_processing', version: 1, granted: true }] },
    });
  });

  it('has friendly text for every voice problem code', () => {
    for (const code of Object.keys(messagesEn.problems.voice)) {
      expect(problemRef(apiError(`voice.${code}`, 400)).key).toBe(`problems.voice.${code}`);
    }
  });
});
