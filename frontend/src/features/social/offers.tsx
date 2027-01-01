'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { Problem } from '@/features/parts/common';
import { day, type T } from './api';

type Consent = components['schemas']['MarketingConsentOut'];
type Channel = Consent['channels'][number]['channel'];

/** Nothing is ticked for the person: the boxes show exactly what they agreed to before. */
function Choices({ data }: { data: Consent }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const lang = useLocale();
  const [chosen, setChosen] = useState<Channel[]>(data.channels.filter((c) => c.granted).map((c) => c.channel));
  const [night, setNight] = useState(data.channels.some((c) => c.granted && c.night_allowed));
  const save = useMutation({
    mutationFn: async (channels: Channel[]) =>
      unwrap(await auth.client.PUT('/v1/me/marketing-consent', {
        body: { channels, night_allowed: channels.length > 0 && night, version: data.version, lang: data.lang as 'en' },
      })),
    onSuccess: (next) => {
      setChosen(next.channels.filter((c) => c.granted).map((c) => c.channel));
      qc.setQueryData(['offers-consent', lang], next);
    },
  });
  const toggle = (c: Channel, on: boolean) => {
    save.reset();
    setChosen((all) => (on ? [...all, c] : all.filter((x) => x !== c)));
  };
  const granted = data.channels.some((c) => c.granted);
  return (
    <div className="space-y-3">
      <p lang={data.lang}>{data.text}</p>
      {data.channels.map((c) => (
        <Checkbox key={c.channel} label={t(`social.channel.${c.channel}`)} checked={chosen.includes(c.channel)} disabled={!data.phone_available} onChange={(e) => toggle(c.channel, e.target.checked)} />
      ))}
      <Checkbox label={<span lang={data.lang}>{data.night_text}</span>} checked={night} disabled={chosen.length === 0} onChange={(e) => { save.reset(); setNight(e.target.checked); }} />
      {data.phone_available ? null : <Alert>{t('social.noPhone')}</Alert>}
      <Problem error={save.error} />
      {save.isSuccess ? <Alert kind="success">{t(save.variables.length ? 'social.saved' : 'social.stopped')}</Alert> : null}
      <Button loading={save.isPending} onClick={() => save.mutate(chosen)}>{t('social.save')}</Button>
      {granted ? <Button variant="secondary" loading={save.isPending} onClick={() => save.mutate([])}>{t('social.stopAll')}</Button> : null}
    </div>
  );
}

export function OffersConsent() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const consent = useQuery({
    queryKey: ['offers-consent', lang],
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/marketing-consent', { params: { query: { lang: lang as 'en' } } })),
  });
  const data = consent.data;
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-bold">{t('social.offersTitle')}</h1>
      <p className="text-gray-700">{t('social.offersIntro')}</p>
      <Problem error={consent.error} />
      {data && !data.offers_enabled ? <Alert>{t('social.notYet')}</Alert> : null}
      {data ? <Choices data={data} /> : null}
      {data?.history.length ? (
        <section className="space-y-1">
          <h2 className="text-lg font-semibold">{t('social.record')}</h2>
          <ul className="space-y-1 text-sm text-gray-700">
            {data.history.map((h, i) => (
              <li key={i}>
                {t(h.revoked_at ? 'social.revoked' : 'social.agreed', {
                  channel: t(`social.channel.${h.channel}`), date: day(h.granted_at), end: h.revoked_at ? day(h.revoked_at) : '',
                })}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </section>
  );
}
