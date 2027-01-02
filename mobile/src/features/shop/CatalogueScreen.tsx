import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { FlatList, RefreshControl, Text, View } from 'react-native';
import type { components } from '@rekebo/api-client';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { useFlags } from '@/lib/client-config';
import { push } from '@/lib/nav';
import { formatPrice, freshnessInfo, type Freshness } from '@/lib/search';
import { parseStock } from '@/lib/templates';
import { Button, Card, Chip, EmptyState, ErrorBanner, FreshnessChip, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';

type Item = components['schemas']['ItemOut'];
type Lang = 'rw' | 'en' | 'fr';
const STATUSES = ['active', 'draft', 'hidden'] as const;
const TYPES = ['service', 'product', 'part', 'device'] as const;

export function CatalogueScreen({ businessId }: { businessId: string }) {
  const { feed } = useFlags();
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const lang = locale as Lang;
  const [status, setStatus] = useState<(typeof STATUSES)[number] | null>(null);
  const [type, setType] = useState<(typeof TYPES)[number] | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const key = ['items', businessId, lang, status, type];

  const list = useInfiniteQuery({
    queryKey: key,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(
        auth.client.GET('/v1/businesses/{business_id}/items', {
          params: {
            path: { business_id: businessId },
            query: { lang, ...(status ? { status: [status] } : {}), ...(type ? { type } : {}), ...(pageParam ? { cursor: pageParam } : {}) },
          },
        }),
      ),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const refresh = () => qc.invalidateQueries({ queryKey: ['items', businessId] });

  const confirmAll = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/items/confirm-all', { params: { path: { business_id: businessId } } })),
    onSuccess: async (out) => {
      setNotice(t('mobile.catalogue.confirmedAll', { count: Object.values(out)[0] ?? 0 }));
      await refresh();
    },
  });

  const header = (
    <View style={{ gap: 12, paddingBottom: 12 }}>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <View style={{ flex: 1 }}><Button title={t('mobile.catalogue.fromTemplate')} onPress={() => push(router, `/biz/${businessId}/template`)} testID="from-template" /></View>
        <View style={{ flex: 1 }}><Button title={t('mobile.catalogue.addItem')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/item`)} testID="add-item" /></View>
      </View>
      <Button title={t('mobile.catalogue.confirmAll')} variant="secondary" loading={confirmAll.isPending} onPress={() => confirmAll.mutate()} testID="confirm-all" />
      {feed ? <Button title={t('arrivals.shop.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/arrivals`)} testID="open-shop-arrivals" /> : null}
      {feed ? <Button title={t('community.shopTitle')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/community`)} testID="open-shop-community" /> : null}
      {feed ? <Button title={t('social.posts.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/posts`)} testID="open-posts" /> : null}
      <Button title={t('mobile.verification.open')} variant="ghost" onPress={() => push(router, `/biz/${businessId}/verification`)} testID="open-verification" />
      {notice ? <Muted>{notice}</Muted> : null}
      {confirmAll.isError ? <ErrorBanner error={confirmAll.error} /> : null}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Chip label={t('mobile.catalogue.allStatuses')} selected={!status} onPress={() => setStatus(null)} />
        {STATUSES.map((s) => <Chip key={s} label={t(`mobile.status.${s}`)} selected={status === s} onPress={() => setStatus(s)} />)}
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Chip label={t('mobile.find.any')} selected={!type} onPress={() => setType(null)} />
        {TYPES.map((x) => <Chip key={x} label={t(`mobile.itemType.${x}`)} selected={type === x} onPress={() => setType(x)} />)}
      </View>
      {list.isError && items.length > 0 ? <RetryBlock error={list.error} hasCache onRetry={() => void list.refetch()} /> : null}
    </View>
  );

  let empty = null;
  if (list.isPending) empty = <Loading />;
  else if (list.isError) empty = <RetryBlock error={list.error} onRetry={() => void list.refetch()} />;
  else if (items.length === 0) empty = <EmptyState title={t('mobile.catalogue.emptyTitle')} body={t('mobile.catalogue.emptyBody')} />;

  return (
    <FlatList
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
      keyboardShouldPersistTaps="handled"
      data={items}
      keyExtractor={(i) => i.id}
      ListHeaderComponent={header}
      ListEmptyComponent={empty ?? undefined}
      refreshControl={<RefreshControl refreshing={list.isRefetching && !list.isFetchingNextPage} onRefresh={() => void list.refetch()} />}
      onEndReached={() => { if (list.hasNextPage && !list.isFetchingNextPage) void list.fetchNextPage(); }}
      renderItem={({ item }) => <ItemRow item={item} businessId={businessId} onChanged={refresh} />}
    />
  );
}

function ItemRow({ item, businessId, onChanged }: { item: Item; businessId: string; onChanged: () => Promise<unknown> }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [stock, setStock] = useState(item.stock == null ? '' : String(item.stock));
  const [stockBad, setStockBad] = useState(false);
  const [archiveAsk, setArchiveAsk] = useState(false);
  const path = { business_id: businessId, item_id: item.id };
  const fresh = freshnessInfo(item.freshness as Freshness, item.last_confirmed_at, new Date(), locale);

  const run = useMutation({
    mutationFn: async (what: 'confirm' | 'stock' | 'archive') => {
      if (what === 'confirm') await call(auth.client.POST('/v1/businesses/{business_id}/items/{item_id}/confirm', { params: { path } }));
      else if (what === 'archive') await call(auth.client.DELETE('/v1/businesses/{business_id}/items/{item_id}', { params: { path } }));
      else {
        const n = parseStock(stock);
        if (Number.isNaN(n)) {
          setStockBad(true);
          return;
        }
        setStockBad(false);
        await call(auth.client.PUT('/v1/businesses/{business_id}/items/{item_id}/stock', { params: { path }, body: { stock: n } }));
      }
    },
    onSuccess: () => onChanged(),
  });
  const price = formatPrice(item.price_min, item.price_max, item.currency, locale);
  return (
    <Card testID={`row-${item.id}`}>
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 16 }}>{item.title}</Text>
      <Muted>{t(`mobile.itemType.${item.type}`)} · {t(`mobile.status.${item.status}`, {})}</Muted>
      <Text style={{ color: th.text, fontSize: 22, fontWeight: '700' }}>{price ?? t('mobile.common.askPrice')}</Text>
      <FreshnessChip level={fresh.level} ago={fresh.ago} />
      {item.type !== 'service' ? (
        <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-end' }}>
          <View style={{ flex: 1 }}>
            <TextField label={t('mobile.item.stock')} keyboardType="number-pad" value={stock} onChangeText={setStock} error={stockBad ? t('mobile.errors.fields.stockNumber') : null} testID={`stock-${item.id}`} />
          </View>
          <Button title={t('mobile.catalogue.saveStock')} variant="secondary" onPress={() => run.mutate('stock')} testID={`save-stock-${item.id}`} />
        </View>
      ) : null}
      {run.isError ? <ErrorBanner error={run.error} /> : null}
      <Button title={t('mobile.catalogue.stillCorrect')} loading={run.isPending && run.variables === 'confirm'} onPress={() => run.mutate('confirm')} testID={`confirm-${item.id}`} />
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <View style={{ flex: 1 }}><Button title={t('mobile.catalogue.edit')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/item?itemId=${item.id}`)} /></View>
        <View style={{ flex: 1 }}>
          {archiveAsk ? (
            <Button title={t('mobile.catalogue.archiveSure')} variant="danger" onPress={() => run.mutate('archive')} testID={`archive-yes-${item.id}`} />
          ) : (
            <Button title={t('mobile.catalogue.archive')} variant="secondary" onPress={() => setArchiveAsk(true)} testID={`archive-${item.id}`} />
          )}
        </View>
      </View>
    </Card>
  );
}
