import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, SwitchRow, TextField, useTheme } from '@/ui';
import type { Lang } from './FeedScreen';

type Follow = components['schemas']['FollowOut'];
type Category = components['schemas']['CategoryOut'];
type Kind = Follow['kind'];
export const flatten = (nodes: Category[]): Category[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

/** Follow, unfollow and mute. Used by the list here and by the button on a shop's page. */
export function useFollows() {
  const { locale } = useI18n();
  const lang = locale as Lang;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const follows = useQuery({ queryKey: ['follows', lang], queryFn: () => call(auth.client.GET('/v1/me/follows', { params: { query: { lang } } })) });
  const onSuccess = () => Promise.all([qc.invalidateQueries({ queryKey: ['follows'] }), qc.invalidateQueries({ queryKey: ['feed'] })]);
  const params = (kind: Kind, id: string) => ({ path: { kind, target_id: id }, query: { lang } });
  const add = useMutation({
    mutationFn: (v: { kind: Kind; id: string }) => call(auth.client.PUT('/v1/me/follows/{kind}/{target_id}', { params: params(v.kind, v.id) })),
    onSuccess,
  });
  const remove = useMutation({
    mutationFn: (v: { kind: Kind; id: string }) =>
      call<unknown>(auth.client.DELETE('/v1/me/follows/{kind}/{target_id}', { params: { path: { kind: v.kind, target_id: v.id } } })),
    onSuccess,
  });
  const mute = useMutation({
    mutationFn: (v: { follow: Follow; muted: boolean }) =>
      call(auth.client.PATCH('/v1/me/follows/{kind}/{target_id}', { params: params(v.follow.kind, v.follow.target_id), body: { promos_muted: v.muted } })),
    onSuccess,
  });
  const items = follows.data?.items ?? [];
  const has = (kind: Kind, id: string) => items.some((f) => f.kind === kind && f.target_id === id);
  return { follows, items, has, add, remove, mute, error: follows.error ?? add.error ?? remove.error ?? mute.error };
}

export function FollowingScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const lang = locale as Lang;
  const { follows, items, has, add, remove, mute, error } = useFollows();
  const [query, setQuery] = useState('');
  const categories = useQuery({ queryKey: ['categories', lang], staleTime: 3_600_000, queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang } } })) });
  const models = useQuery({ queryKey: ['device-models'], staleTime: 3_600_000, queryFn: () => call(auth.client.GET('/v1/device-models')) });
  const wanted = query.trim().toLowerCase();
  // Models are searched, not listed: there are too many to scroll on a small screen.
  const matches = wanted.length < 2 ? [] : (models.data ?? []).filter((m) => `${m.brand} ${m.name}`.toLowerCase().includes(wanted)).slice(0, 8);
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      {error ? <ErrorBanner error={error} /> : null}
      {follows.isPending ? <Loading /> : null}
      {follows.isSuccess && items.length === 0 ? <Muted>{t('social.followingEmpty')}</Muted> : null}
      {items.map((f) => (
        <Card key={`${f.kind}-${f.target_id}`}>
          <Text style={{ color: th.text, fontWeight: '600', fontSize: 16 }}>{f.name}</Text>
          <Muted>{t(`social.kind.${f.kind}`)}</Muted>
          {f.kind === 'shop' ? <SwitchRow label={t('social.allowOffers')} value={!f.promos_muted} onValueChange={(v) => mute.mutate({ follow: f, muted: !v })} /> : null}
          <Button title={t('social.unfollow')} variant="ghost" onPress={() => remove.mutate({ kind: f.kind, id: f.target_id })} testID={`unfollow-${f.target_id}`} />
        </Card>
      ))}
      <Heading>{t('social.addCategory')}</Heading>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {flatten(categories.data ?? []).filter((c) => !has('category', c.id)).map((c) => <Chip key={c.id} label={c.name} selected={false} onPress={() => add.mutate({ kind: 'category', id: c.id })} />)}
      </View>
      <TextField label={t('social.addModel')} value={query} onChangeText={setQuery} testID="model-search" />
      {matches.map((m) => <Button key={m.id} variant="secondary" title={`${m.brand} ${m.name}`} disabled={has('device_model', m.id)} onPress={() => add.mutate({ kind: 'device_model', id: m.id })} testID={`model-${m.id}`} />)}
    </ScrollView>
  );
}

export function FollowShopButton({ slug }: { slug: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const news = useQuery({
    queryKey: ['public-posts', slug],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/public/businesses/{slug}/posts', { params: { path: { slug } } })),
  });
  const { has, add, remove, error } = useFollows();
  if (!news.data) return null;
  const id = news.data.shop_id;
  const on = has('shop', id);
  return (
    <View style={{ gap: 6 }}>
      <Button
        title={t(on ? 'social.unfollow' : 'social.followShop')}
        variant="secondary"
        loading={add.isPending || remove.isPending}
        onPress={() => (on ? remove : add).mutate({ kind: 'shop', id })}
        testID="follow-shop"
      />
      <Muted>{t('social.followers', { count: news.data.followers })}</Muted>
      {error ? <ErrorBanner error={error} /> : null}
    </View>
  );
}
