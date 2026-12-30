import type { VoiceDraft } from '@rekebo/validators';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AudioQuality, IOSOutputFormat, requestRecordingPermissionsAsync, setAudioModeAsync, useAudioRecorder, type RecordingOptions } from 'expo-audio';
import { File } from 'expo-file-system';
import { useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useFlags } from '@/lib/client-config';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, ErrorBanner, Heading, Muted } from '@/ui';

export interface Heard {
  attemptId: string;
  transcript: string;
  draft: VoiceDraft;
}

/** Mono AAC, small enough for 2G: 30 seconds is about 120 KB. */
const SPEECH: RecordingOptions = {
  extension: '.m4a',
  sampleRate: 16000,
  numberOfChannels: 1,
  bitRate: 32000,
  android: { outputFormat: 'mpeg4', audioEncoder: 'aac' },
  ios: { outputFormat: IOSOutputFormat.MPEG4AAC, audioQuality: AudioQuality.LOW },
  web: { mimeType: 'audio/webm', bitsPerSecond: 32000 },
};

/** S24 Sauti pilot. Speaking fills the form; only the customer can send it. */
export function VoicePanel({ onHeard }: { onHeard: (heard: Heard) => void }) {
  // The recorder is only created once the server says voice is on.
  return useFlags().voice ? <Panel onHeard={onHeard} /> : null;
}

function Panel({ onHeard }: { onHeard: (heard: Heard) => void }) {
  const { t, locale } = useI18n();
  const lang = locale as 'rw' | 'en' | 'fr';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const recorder = useAudioRecorder(SPEECH);
  const [state, setState] = useState<'idle' | 'recording' | 'working'>('idle');
  const [note, setNote] = useState<'voice.micDenied' | 'voice.noSpeech' | 'voice.failed' | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stopRef = useRef<() => void>(() => undefined);
  const status = useQuery({ queryKey: ['voice-status'], retry: false, queryFn: () => call(auth.client.GET('/v1/voice/status')) });
  const s = status.data;

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  useEffect(() => {
    stopRef.current = () => void stop();
  });

  if (!s?.enabled) return null;

  async function allow() {
    setError(null);
    try {
      await call(auth.client.PUT('/v1/me/consents', { body: { items: [{ purpose: 'voice_processing', version: s!.consent_version, granted: true }] } }));
      await qc.invalidateQueries({ queryKey: ['voice-status'] });
    } catch (e) {
      setError(e);
    }
  }

  async function record() {
    setNote(null);
    setError(null);
    setSaid(null);
    try {
      if (!(await requestRecordingPermissionsAsync()).granted) return setNote('voice.micDenied');
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setState('recording');
      timer.current = setTimeout(() => stopRef.current(), s!.max_seconds * 1000);
    } catch {
      setNote('voice.failed');
    }
  }

  async function stop() {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    setState('working');
    let uri: string | null = null;
    try {
      await recorder.stop();
      await setAudioModeAsync({ allowsRecording: false });
      uri = recorder.uri;
      if (!uri) return setNote('voice.failed');
      const blob = await (await fetch(uri)).blob();
      const result = await call(
        auth.client.POST('/v1/voice/requests/draft', {
          params: { query: { language: lang, lang } },
          // The recording is the body itself, not JSON.
          body: blob as unknown as string,
          bodySerializer: (b: unknown) => b as Blob,
          headers: { 'Content-Type': 'audio/mp4' },
        }),
      );
      if (result.status !== 'ok') setNote(result.status === 'no_speech' ? 'voice.noSpeech' : 'voice.failed');
      else {
        setSaid(result.transcript);
        onHeard({ attemptId: result.attempt_id, transcript: result.transcript, draft: result.draft });
      }
    } catch (e) {
      setError(e);
    } finally {
      // The recording must not stay on the phone, whether or not it was understood.
      if (uri) {
        try {
          new File(uri).delete();
        } catch {
          // The cache is cleared by the system in any case.
        }
      }
      setState('idle');
      void qc.invalidateQueries({ queryKey: ['voice-status'] });
    }
  }

  return (
    <View style={{ gap: 8 }} testID="voice-panel">
      <Heading>{t('voice.title')}</Heading>
      <Muted>{t('voice.hint')}</Muted>
      {!s.consent_granted ? (
        <>
          <Muted>{t('voice.consent')}</Muted>
          <Button title={t('voice.allow')} variant="secondary" onPress={() => void allow()} testID="voice-allow" />
        </>
      ) : state === 'recording' ? (
        <Button title={t('voice.stop')} onPress={() => void stop()} testID="voice-stop" />
      ) : (
        <>
          <Button title={t('voice.record')} variant="secondary" loading={state === 'working'} onPress={() => void (s.remaining_today > 0 && record())} testID="voice-record" />
          <Muted>{t('voice.left', { count: s.remaining_today })}</Muted>
        </>
      )}
      {said ? <Banner kind="success">{`${t('voice.heard', { text: said })}\n${t('voice.check')}`}</Banner> : null}
      {note ? <Banner>{t(note)}</Banner> : null}
      {error ? <ErrorBanner error={error} /> : null}
    </View>
  );
}
