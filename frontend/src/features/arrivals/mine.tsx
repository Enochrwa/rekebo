'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { useWatches } from './api';
import { ArrivalCard } from './card';

type Preferences = components['schemas']['PreferencesIO'];
const SWITCHES = [['follow_alerts', 'arrivals.followAlerts'], ['push_new', 'arrivals.pushNew'], ['upgrade_suggestions', 'arrivals.upgradeSuggestions']] as const;

function Alerts() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const prefs = useQuery({ queryKey: ['arrival-preferences'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/arrivals/preferences')) });
  const save = useMutation({
    mutationFn: async (body: Preferences) => unwrap(await auth.client.PUT('/v1/me/arrivals/preferences', { body })),
    onSuccess: (saved) => {
      qc.setQueryData(['arrival-preferences'], saved);
      return qc.invalidateQueries({ queryKey: ['arrival-upgrades'] });
    },
  });
  const value = prefs.data;
  return (
    <fieldset className="space-y-2">
      <legend className="text-lg font-semibold">{t('arrivals.settings')}</legend>
      <Problem error={prefs.error ?? save.error} />
      {value ? SWITCHES.map(([key, text]) => (
        <label key={key} className="flex min-h-12 items-center gap-3">
          <input type="checkbox" className="size-5" checked={value[key]} disabled={save.isPending} onChange={(e) => save.mutate({ ...value, [key]: e.target.checked })} />
          <span>{t(text)}</span>
        </label>
      )) : null}
      <p className="text-sm text-gray-600">{t('arrivals.capsNote')}</p>
    </fieldset>
  );
}

function Upgrades() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const upgrades = useQuery({ queryKey: ['arrival-upgrades', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/me/arrivals/upgrades', { params: { query: { lang: lang as 'en' } } })) });
  if (!upgrades.data?.items.length) return null;
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{t('arrivals.upgradeTitle')}</h2>
      {upgrades.data.items.map((u) => (
        <ArrivalCard key={`${u.device_id}-${u.arrival.id}`} item={u.arrival}>
          <p className="text-sm">{t('arrivals.upgradeFor', { device: u.device_name })}</p>
          <Link href={`/me/trade-ins/new?device=${u.device_id}`} className="text-teal-700 underline">{t('arrivals.tradeIn', { device: u.device_name })}</Link>
        </ArrivalCard>
      ))}
    </section>
  );
}

export function MyArrivals() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const { list, toggle } = useWatches(lang);
  const followed = useInfiniteQuery({
    queryKey: ['followed-arrivals', lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/me/arrivals', { params: { query: { lang: lang as 'en', ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = followed.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{t('arrivals.mineTitle')}</h1>
        <Link href="/arrivals" className="text-teal-700 underline">{t('arrivals.browseAll')}</Link>
      </header>
      <Upgrades />
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t('arrivals.savedTitle')}</h2>
        <Problem error={list.error ?? toggle.error} />
        {list.data && list.data.items.length === 0 ? <p className="text-gray-600">{t('arrivals.savedEmpty')}</p> : null}
        {list.data?.items.map((a) => (
          <ArrivalCard key={a.id} item={a}>
            {a.reminder && a.availability === 'upcoming' ? <Button variant="ghost" onClick={() => toggle.mutate({ id: a.id, kind: 'reminder', on: false })}>{t('arrivals.notifying')}</Button> : null}
            {a.saved ? <Button variant="ghost" onClick={() => toggle.mutate({ id: a.id, kind: 'saved', on: false })}>{t('arrivals.saved')}</Button> : null}
          </ArrivalCard>
        ))}
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t('arrivals.fromFollowed')}</h2>
        <Problem error={followed.error} />
        {followed.isSuccess && items.length === 0 ? <p className="text-gray-600">{t('arrivals.followingEmpty')}</p> : null}
        {items.map((a) => <ArrivalCard key={a.id} item={a} />)}
        {followed.hasNextPage ? <Button variant="secondary" onClick={() => void followed.fetchNextPage()}>{t('arrivals.loadMore')}</Button> : null}
      </section>
      <Alerts />
    </div>
  );
}
