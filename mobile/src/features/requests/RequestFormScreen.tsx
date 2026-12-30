import { applyVoice, voiceCorrections } from '@rekebo/validators';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { getPosition, pickPhoto, takePhoto, type CapturedPhoto } from '@/lib/device';
import { useI18n } from '@/lib/i18n';
import { uploadPhoto } from '@/lib/media';
import { REQUEST_KIND, type QueuedRequest } from '@/lib/outbox-handlers';
import { useOutbox } from '@/lib/outbox-provider';
import { PushPromptCard } from '@/lib/push/PushPrompt';
import { isNetworkError } from '@/lib/call';
import { push } from '@/lib/nav';
import { Banner, Button, Chip, ErrorBanner, Heading, Muted, SwitchRow, TextField, useTheme } from '@/ui';
import { VoicePanel, type Heard } from './VoicePanel';
import { emptyDraft, isComplete, toBody, URGENCIES, type Draft } from './model';

const MAX_PHOTOS = 3;
type Lang = 'rw' | 'en' | 'fr';

export function RequestFormScreen() {
  const { t, locale } = useI18n();
  const lang = locale as Lang;
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [photos, setPhotos] = useState<CapturedPhoto[]>([]);
  const [noLocation, setNoLocation] = useState(false);
  const [incomplete, setIncomplete] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const box = useOutbox();
  // A retry after a dropped connection must not upload twice or create two requests.
  const uploaded = useRef(new Map<string, string>());
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const heard = useRef<Heard | null>(null);
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));

  const options = useQuery({
    queryKey: ['request-options', lang],
    queryFn: () => call(auth.client.GET('/v1/public/request-options', { params: { query: { lang } } })),
  });
  const districts = useQuery({
    queryKey: ['districts', lang],
    queryFn: () => call(auth.client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang } } })),
  });
  const device = options.data?.find((o) => o.id === draft.categoryId);

  async function locate() {
    setNoLocation(false);
    const p = await getPosition();
    if (p.ok) set({ coords: p.coords });
    else setNoLocation(true);
  }

  async function addPhoto(source: () => ReturnType<typeof pickPhoto>) {
    const result = await source();
    if (result.ok) setPhotos((p) => [...p, result.photo].slice(0, MAX_PHOTOS));
  }

  async function submit() {
    setError(null);
    setSaved(false);
    setIncomplete(!isComplete(draft));
    if (!isComplete(draft)) return;
    setBusy(true);
    try {
      // The key belongs to the content of the request, not to the attempt: whoever sends it later (this screen or
      // the outbox) uses the same one, so the server can recognise a duplicate.
      const serialized = JSON.stringify([draft, photos.map((p) => p.uri)]);
      if (attempt.current?.body !== serialized) {
        attempt.current = { body: serialized, key: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}` };
      }
      const key = attempt.current.key;
      const ids: string[] = [];
      for (const photo of photos) {
        const id = uploaded.current.get(photo.uri) ?? (await uploadPhoto(auth, photo.uri, 'request_photo', photo.mime)).id;
        uploaded.current.set(photo.uri, id);
        ids.push(id);
      }
      const body = toBody(draft, ids);
      const created = await call(
        auth.client.POST('/v1/requests', { params: { header: { 'Idempotency-Key': key }, query: { lang } }, body }),
      );
      const said = heard.current;
      if (said) {
        // Pilot measurement: which heard fields were changed. Never holds up the customer.
        heard.current = null;
        void auth.client
          .POST('/v1/voice/attempts/{attempt_id}/outcome', { params: { path: { attempt_id: said.attemptId } }, body: { corrected: voiceCorrections(draft, said.draft) } })
          .catch(() => undefined);
      }
      setDraft(emptyDraft);
      setPhotos([]);
      attempt.current = null;
      await qc.invalidateQueries({ queryKey: ['my-requests'] });
      push(router, `/requests/${created.id}`);
    } catch (e) {
      if (isNetworkError(e) && box.ready && attempt.current) {
        // No signal: keep the request (and the photos already uploaded) on the phone and send it later.
        const queued: QueuedRequest = {
          draft, lang,
          photos: photos.map((p) => ({ uri: p.uri, mime: p.mime ?? null, ...(uploaded.current.has(p.uri) ? { mediaId: uploaded.current.get(p.uri) } : {}) })),
        };
        await box.enqueue(REQUEST_KIND, queued, attempt.current.key);
        setDraft(emptyDraft);
        setPhotos([]);
        attempt.current = null;
        heard.current = null;
        uploaded.current.clear();
        setSaved(true);
      } else {
        setError(e);
      }
    } finally {
      setBusy(false);
    }
  }

  const rowStyle = { flexDirection: 'row', flexWrap: 'wrap', gap: 8 } as const;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Muted>{t('requests.intro')}</Muted>
      {saved ? <Banner kind="success">{t('outbox.saved')}</Banner> : null}
      {saved ? <PushPromptCard /> : null}
      {box.waiting > 0 ? <Button title={t('outbox.link', { n: box.waiting })} variant="secondary" onPress={() => push(router, '/outbox')} testID="open-outbox" /> : null}
      <Button title={t('requests.mine')} variant="ghost" onPress={() => push(router, '/requests')} testID="my-requests" />
      <VoicePanel
        onHeard={(h) => {
          heard.current = h;
          setDraft((d) => applyVoice(d, h.draft, h.transcript));
        }}
      />
      <Heading>{t('requests.device')}</Heading>
      {options.isError ? <ErrorBanner error={options.error} /> : null}
      <View style={rowStyle}>
        {options.data?.map((o) => (
          <Chip key={o.id} label={o.name} selected={o.id === draft.categoryId} onPress={() => set({ categoryId: o.id, faultCode: '' })} />
        ))}
      </View>
      {device ? (
        <>
          <Heading>{t('requests.fault')}</Heading>
          <View style={rowStyle}>
            {device.faults.map((f) => (
              <Chip key={f} label={t(`requests.faults.${f}`)} selected={draft.faultCode === f} onPress={() => set({ faultCode: draft.faultCode === f ? '' : f })} />
            ))}
          </View>
        </>
      ) : null}
      <TextField label={t('requests.description')} hint={t('requests.descriptionHint')} multiline maxLength={600} value={draft.description} onChangeText={(description) => set({ description })} />
      <Heading>{t('requests.district')}</Heading>
      <View style={rowStyle}>
        {districts.data?.map((d) => (
          <Chip key={d.id} label={d.name} selected={d.id === draft.districtId} onPress={() => set({ districtId: d.id })} />
        ))}
      </View>
      <Button title={draft.coords ? t('requests.locationSet') : t('requests.useLocation')} variant="secondary" onPress={() => void locate()} />
      {noLocation ? <Banner>{t('requests.locationDenied')}</Banner> : null}
      <Heading>{t('requests.urgency')}</Heading>
      <View style={rowStyle}>
        {URGENCIES.map((u) => (
          <Chip key={u} label={t(`requests.urgencyOptions.${u}`)} selected={draft.urgency === u} onPress={() => set({ urgency: u })} />
        ))}
      </View>
      <Heading>{t('requests.photos')}</Heading>
      <View style={rowStyle}>
        {photos.map((p, i) => (
          <View key={p.uri} style={{ gap: 4 }}>
            <Image source={{ uri: p.uri }} style={{ width: 88, height: 88, borderRadius: 8 }} accessibilityIgnoresInvertColors />
            <Button title={t('requests.removePhoto', { n: i + 1 })} variant="ghost" onPress={() => setPhotos((all) => all.filter((x) => x.uri !== p.uri))} />
          </View>
        ))}
      </View>
      {photos.length < MAX_PHOTOS ? (
        <View style={rowStyle}>
          <Button title={t('photos.take')} variant="secondary" onPress={() => void addPhoto(takePhoto)} />
          <Button title={t('photos.add')} variant="secondary" onPress={() => void addPhoto(pickPhoto)} />
        </View>
      ) : null}
      <SwitchRow label={t('requests.sharePhone')} value={draft.sharePhone} onValueChange={(sharePhone) => set({ sharePhone })} />
      <SwitchRow label={t('requests.notifyWhatsapp')} value={draft.whatsapp} onValueChange={(whatsapp) => set({ whatsapp })} />
      <SwitchRow label={t('requests.notifySms')} value={draft.sms} onValueChange={(sms) => set({ sms })} />
      <SwitchRow label={t('requests.terms')} value={draft.acceptTerms} onValueChange={(acceptTerms) => set({ acceptTerms })} />
      {incomplete ? <Text accessibilityRole="alert" style={{ color: th.danger }}>{t('requests.incomplete')}</Text> : null}
      {error ? <ErrorBanner error={error} /> : null}
      <Button title={t('requests.send')} loading={busy} onPress={() => void submit()} testID="send-request" />
    </ScrollView>
  );
}
