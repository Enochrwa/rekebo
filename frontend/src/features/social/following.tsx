'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from '@/features/parts/common';
import type { Follow, FollowKind, T } from './api';

type Category = components['schemas']['CategoryOut'];
const flatten = (nodes: Category[]): Category[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

export function Following() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  // A shop page (which ships no JavaScript) links here with ?shop=<address>.
  const slug = useSearchParams()?.get('shop') ?? null;
  const key = ['follows', lang];
  const follows = useQuery({
    queryKey: key,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/follows', { params: { query: { lang: lang as 'en' } } })),
  });
  const wanted = useQuery({
    queryKey: ['public-shop', slug],
    enabled: !!slug,
    queryFn: async () => {
      const path = { slug: slug! };
      const [shop, news] = await Promise.all([
        auth.client.GET('/v1/public/businesses/{slug}', { params: { path } }),
        auth.client.GET('/v1/public/businesses/{slug}/posts', { params: { path } }),
      ]);
      return { id: unwrap(news).shop_id, name: unwrap(shop).name };
    },
  });
  const categories = useQuery({
    queryKey: ['categories', lang],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/categories', { params: { query: { lang: lang as 'en' } } })),
  });
  const models = useQuery({
    queryKey: ['device-models'],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/device-models')),
  });
  const done = () => Promise.all([qc.invalidateQueries({ queryKey: ['follows'] }), qc.invalidateQueries({ queryKey: ['feed'] })]);
  const path = (kind: FollowKind, id: string) => ({ path: { kind, target_id: id }, query: { lang: lang as 'en' } });
  const add = useMutation({
    mutationFn: async (v: { kind: FollowKind; id: string }) => unwrap(await auth.client.PUT('/v1/me/follows/{kind}/{target_id}', { params: path(v.kind, v.id) })),
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: async (f: Follow) => {
      const r = await auth.client.DELETE('/v1/me/follows/{kind}/{target_id}', { params: { path: { kind: f.kind, target_id: f.target_id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: done,
  });
  const mute = useMutation({
    mutationFn: async (v: { follow: Follow; muted: boolean }) =>
      unwrap(await auth.client.PATCH('/v1/me/follows/{kind}/{target_id}', { params: path(v.follow.kind, v.follow.target_id), body: { promos_muted: v.muted } })),
    onSuccess: done,
  });
  const items = follows.data?.items ?? [];
  const has = (kind: FollowKind, id: string) => items.some((f) => f.kind === kind && f.target_id === id);
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-bold">{t('social.followingTitle')}</h1>
      <p className="flex gap-4 text-sm">
        <Link href="/me/feed" className="text-teal-700 underline">{t('social.feedTitle')}</Link>
        <Link href="/me/offers" className="text-teal-700 underline">{t('social.offersLink')}</Link>
      </p>
      <Problem error={follows.error ?? wanted.error ?? add.error ?? remove.error ?? mute.error} />
      {wanted.data ? (
        <div className="space-y-2 rounded-lg border border-teal-600 p-3">
          <p className="font-semibold">{wanted.data.name}</p>
          {has('shop', wanted.data.id)
            ? <p role="status">{t('social.following')}</p>
            : <Button loading={add.isPending} onClick={() => add.mutate({ kind: 'shop', id: wanted.data.id })}>{t('social.follow')}</Button>}
        </div>
      ) : null}
      {follows.isSuccess && items.length === 0 ? <p className="text-gray-600">{t('social.followingEmpty')}</p> : null}
      <ul className="divide-y divide-gray-200">
        {items.map((f) => (
          <li key={`${f.kind}-${f.target_id}`} className="space-y-2 py-3">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium">{f.slug ? <Link href={`/${f.slug}`} prefetch={false} className="underline">{f.name}</Link> : f.name}</p>
                <p className="text-sm text-gray-600">{t(`social.kind.${f.kind}`)}</p>
              </div>
              <button type="button" className="min-h-12 shrink-0 px-2 text-sm text-danger underline" onClick={() => remove.mutate(f)}>{t('social.unfollow')}</button>
            </div>
            {f.kind === 'shop' ? <Checkbox label={t('social.allowOffers')} checked={!f.promos_muted} onChange={(e) => mute.mutate({ follow: f, muted: !e.target.checked })} /> : null}
          </li>
        ))}
      </ul>
      <label className={label}>{t('social.addCategory')}
        <select className={input} value="" onChange={(e) => e.target.value && add.mutate({ kind: 'category', id: e.target.value })}>
          <option value="">{t('social.choose')}</option>
          {flatten(categories.data ?? []).filter((c) => !has('category', c.id)).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </label>
      <label className={label}>{t('social.addModel')}
        <select className={input} value="" onChange={(e) => e.target.value && add.mutate({ kind: 'device_model', id: e.target.value })}>
          <option value="">{t('social.choose')}</option>
          {(models.data ?? []).filter((m) => !has('device_model', m.id)).map((m) => <option key={m.id} value={m.id}>{`${m.brand} ${m.name}`}</option>)}
        </select>
      </label>
    </section>
  );
}
