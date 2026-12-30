'use client';

import { ApiError, unwrap } from '@rekebo/api-client';
import type { VoiceDraft } from '@rekebo/validators';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useEffect, useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';

export interface Heard {
  attemptId: string;
  transcript: string;
  draft: VoiceDraft;
}

/**
 * S24 Sauti pilot: speak, then check the form. Shown only when the server has voice switched on;
 * nothing here ever sends a request.
 */
export function VoicePanel({ onHeard }: { onHeard: (heard: Heard) => void }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [state, setState] = useState<'idle' | 'recording' | 'working'>('idle');
  const [message, setMessage] = useState<string | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const status = useQuery({
    queryKey: ['voice-status'],
    retry: false,
    queryFn: async () => unwrap(await auth.client.GET('/v1/voice/status')),
  });

  const release = () => {
    if (timer.current) clearTimeout(timer.current);
    recorder.current?.stream.getTracks().forEach((track) => track.stop());
  };
  // Leaving the page must switch the microphone off, without sending anything.
  useEffect(
    () => () => {
      if (recorder.current) recorder.current.onstop = null;
      release();
    },
    [],
  );

  const s = status.data;
  if (!s?.enabled) return null;

  const fail = (e: unknown) => {
    if (e instanceof ApiError) {
      const ref = problemRef(e);
      setMessage(t(ref.key, ref.values));
    } else setMessage(t('voice.failed'));
  };

  async function allow() {
    setMessage(null);
    try {
      unwrap(
        await auth.client.PUT('/v1/me/consents', {
          body: { items: [{ purpose: 'voice_processing', version: s!.consent_version, granted: true }] },
        }),
      );
      await qc.invalidateQueries({ queryKey: ['voice-status'] });
    } catch (e) {
      fail(e);
    }
  }

  async function send(blob: Blob) {
    setState('working');
    try {
      const result = unwrap(
        await auth.client.POST('/v1/voice/requests/draft', {
          params: { query: { language: apiLang(), lang: apiLang() } },
          // The recording is the body itself, not JSON.
          body: blob as unknown as string,
          bodySerializer: (b: unknown) => b as Blob,
          headers: { 'Content-Type': blob.type || 'audio/webm' },
        }),
      );
      if (result.status !== 'ok') {
        setMessage(t(result.status === 'no_speech' ? 'voice.noSpeech' : 'voice.failed'));
      } else {
        setSaid(result.transcript);
        onHeard({ attemptId: result.attempt_id, transcript: result.transcript, draft: result.draft });
      }
    } catch (e) {
      fail(e);
    } finally {
      setState('idle');
      void qc.invalidateQueries({ queryKey: ['voice-status'] });
    }
  }

  async function record() {
    setMessage(null);
    setSaid(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      return setMessage(t('voice.micDenied'));
    }
    try {
      const rec = new MediaRecorder(stream, { audioBitsPerSecond: 32_000 });
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        release();
        void send(new Blob(chunks, { type: rec.mimeType || 'audio/webm' }));
      };
      recorder.current = rec;
      rec.start();
      setState('recording');
      timer.current = setTimeout(() => rec.state === 'recording' && rec.stop(), s!.max_seconds * 1000);
    } catch {
      stream.getTracks().forEach((track) => track.stop());
      setMessage(t('voice.failed'));
    }
  }

  return (
    <section aria-labelledby="voice-h" className="space-y-2 rounded-lg border border-gray-200 bg-white p-3">
      <h2 id="voice-h" className="font-semibold">{t('voice.title')}</h2>
      <p className="text-sm text-gray-600">{t('voice.hint')}</p>
      {!s.consent_granted ? (
        <>
          <p className="text-sm">{t('voice.consent')}</p>
          <Button type="button" variant="secondary" onClick={() => void allow()}>{t('voice.allow')}</Button>
        </>
      ) : state === 'recording' ? (
        <Button type="button" onClick={() => recorder.current?.stop()}>{t('voice.stop')}</Button>
      ) : (
        <>
          <Button type="button" variant="secondary" loading={state === 'working'} disabled={s.remaining_today === 0} onClick={() => void record()}>
            {t('voice.record')}
          </Button>
          <p className="text-sm text-gray-600">{t('voice.left', { count: s.remaining_today })}</p>
        </>
      )}
      <div aria-live="polite" className="space-y-1">
        {state === 'working' ? <p className="text-sm">{t('voice.working')}</p> : null}
        {said ? (
          <>
            <p className="text-sm">{t('voice.heard', { text: said })}</p>
            <p className="text-sm font-semibold">{t('voice.check')}</p>
          </>
        ) : null}
        {message ? <Alert>{message}</Alert> : null}
      </div>
    </section>
  );
}
