import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { leafCategories, useCategories } from '@/features/find/queries';
import { newKey } from '@/features/quotes/model';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, TextField, useTheme } from '@/ui';
import { ArrivalCard } from './ArrivalCard';
import { CONDITIONS, type Condition, type ShopArrival } from './model';

const EMPTY = { title: '', description: '', price: '', quantity: '1', sizes: '', model: '', hours: '24' };
const row = { flexDirection: 'row', flexWrap: 'wrap', gap: 8 } as const;
const digits = (v: string) => v.replace(/[^0-9]/g, '');

function Composer({ businessId, onDone }: { businessId: string; onDone: () => void }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const lang = locale as Lang;
  const [f, setF] = useState(EMPTY);
  const [category, setCategory] = useState<string | null>(null);
  const [condition, setCondition] = useState<Condition>('new');
  const [later, setLater] = useState(false);
  const [photos, setPhotos] = useState<Photo[]>([]);
  // One key per draft: a retry on a bad connection cannot publish it twice.
  const [key, setKey] = useState(() => newKey());
  const categories = useCategories();
  const choices = leafCategories(categories.data).filter((c) => c.kind === 'device' || c.kind === 'product');
  const wearable = choices.find((c) => c.id === category)?.kind === 'product';
  const models = useQuery({ queryKey: ['device-models'], staleTime: 3_600_000, queryFn: () => call(auth.client.GET('/v1/device-models')) });
  const fitting = (models.data ?? []).filter((m) => m.category_id === category);
  const publish = useMutation({
    mutationFn: () =>
      call(auth.client.POST('/v1/businesses/{business_id}/arrivals', {
        params: { path: { business_id: businessId }, header: { 'Idempotency-Key': key }, query: { lang } },
        body: {
          category_id: category!, device_model_id: wearable ? null : f.model || null,
          title: f.title, description: f.description, lang, condition,
          price: Number(f.price), quantity: Number(f.quantity),
          sizes: wearable ? f.sizes.split(',').map((s) => s.trim()).filter(Boolean) : [],
          photo_ids: photos.map((p) => p.id),
          drops_at: later ? new Date(Date.now() + Number(f.hours) * 3_600_000).toISOString() : null,
        },
      })),
    onSuccess: () => { setF(EMPTY); setPhotos([]); setLater(false); setKey(newKey()); onDone(); },
  });
  const set = (patch: Partial<typeof EMPTY>) => { publish.reset(); setF((old) => ({ ...old, ...patch })); };
  const ready = f.title.trim().length >= 3 && Number(f.price) > 0 && f.quantity !== '' && !!category && photos.length > 0 && (!later || Number(f.hours) > 0);
  return (
    <View style={{ gap: 10 }}>
      <Heading>{t('arrivals.shop.new')}</Heading>
      <Muted>{t('arrivals.category')}</Muted>
      <View style={row}>
        {choices.map((c) => <Chip key={c.id} label={c.name} selected={category === c.id} testID={`arrival-category-${c.id}`} onPress={() => { setCategory(c.id); set({ model: '' }); }} />)}
      </View>
      <TextField label={t('arrivals.shop.name')} maxLength={120} value={f.title} onChangeText={(v) => set({ title: v })} testID="arrival-title" />
      <View style={row}>
        {CONDITIONS.map((c) => <Chip key={c} label={t(`arrivals.condition.${c}`)} selected={condition === c} onPress={() => setCondition(c)} />)}
      </View>
      <TextField label={t('arrivals.shop.price')} keyboardType="number-pad" value={f.price} onChangeText={(v) => set({ price: digits(v) })} testID="arrival-price" />
      <TextField label={t('arrivals.shop.quantity')} keyboardType="number-pad" value={f.quantity} onChangeText={(v) => set({ quantity: digits(v) })} testID="arrival-quantity" />
      {wearable ? <TextField label={t('arrivals.shop.sizes')} value={f.sizes} onChangeText={(v) => set({ sizes: v })} testID="arrival-sizes" /> : null}
      {!wearable && fitting.length ? (
        <>
          <Muted>{t('arrivals.shop.model')}</Muted>
          <View style={row}>
            {fitting.map((m) => <Chip key={m.id} label={`${m.brand} ${m.name}`} selected={f.model === m.id} onPress={() => set({ model: f.model === m.id ? '' : m.id })} />)}
          </View>
        </>
      ) : null}
      <TextField label={t('arrivals.shop.description')} multiline maxLength={800} value={f.description} onChangeText={(v) => set({ description: v })} testID="arrival-description" />
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="arrival_photo" max={4} label={t('arrivals.shop.photos')} />
      <SwitchRow label={t('arrivals.shop.drop')} value={later} onValueChange={setLater} />
      {later ? <TextField label={t('arrivals.shop.dropInHours')} keyboardType="number-pad" value={f.hours} onChangeText={(v) => set({ hours: digits(v) })} testID="arrival-hours" /> : null}
      {publish.error ? <ErrorBanner error={publish.error} /> : null}
      {publish.isSuccess ? <Banner kind="success">{t('arrivals.shop.published')}</Banner> : null}
      <Button title={t('arrivals.shop.publish')} loading={publish.isPending} disabled={!ready} onPress={() => publish.mutate()} testID="arrival-publish" />
    </View>
  );
}

function Row({ businessId, item, manage, onChange }: { businessId: string; item: ShopArrival; manage: boolean; onChange: () => void }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const a = item.arrival;
  const [price, setPrice] = useState(String(a.price));
  const [quantity, setQuantity] = useState(String(a.quantity ?? 0));
  const [sure, setSure] = useState(false);
  const path = { business_id: businessId, arrival_id: a.id };
  const update = useMutation({
    mutationFn: () => call(auth.client.PATCH('/v1/businesses/{business_id}/arrivals/{arrival_id}', { params: { path, query: { lang: locale as Lang } }, body: { price: Number(price), quantity: Number(quantity) } })),
    onSuccess: onChange,
  });
  const remove = useMutation({
    mutationFn: () => call<unknown>(auth.client.DELETE('/v1/businesses/{business_id}/arrivals/{arrival_id}', { params: { path } })),
    onSuccess: onChange,
  });
  const error = update.error ?? remove.error;
  return (
    <ArrivalCard item={a}>
      {item.status === 'hidden' ? <Banner kind="error">{t('arrivals.shop.hidden', { reason: item.hidden_reason ?? '' })}</Banner> : null}
      <Muted>{t('arrivals.shop.interest', { saved: item.saved, reminders: item.reminders })}</Muted>
      {manage ? (
        <>
          <TextField label={t('arrivals.shop.price')} keyboardType="number-pad" value={price} onChangeText={(v) => { update.reset(); setPrice(digits(v)); }} testID={`price-${a.id}`} />
          <TextField label={t('arrivals.shop.quantity')} keyboardType="number-pad" value={quantity} onChangeText={(v) => { update.reset(); setQuantity(digits(v)); }} testID={`quantity-${a.id}`} />
          {error ? <ErrorBanner error={error} /> : null}
          {update.isSuccess ? <Banner kind="success">{t('arrivals.shop.updated')}</Banner> : null}
          <Button title={t('arrivals.shop.update')} variant="secondary" loading={update.isPending} disabled={!(Number(price) > 0) || quantity === ''} onPress={() => update.mutate()} testID={`update-${a.id}`} />
          <Button title={t(sure ? 'arrivals.shop.removeConfirm' : 'arrivals.shop.remove')} variant={sure ? 'danger' : 'ghost'} onPress={() => (sure ? remove.mutate() : setSure(true))} testID={`remove-${a.id}`} />
        </>
      ) : null}
    </ArrivalCard>
  );
}

export function ShopArrivalsScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const lang = locale as Lang;
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path: { business_id: businessId } } })) });
  const manage = shop.data?.my_role === 'owner' || shop.data?.my_role === 'manager';
  const list = useInfiniteQuery({
    queryKey: ['shop-arrivals', businessId, lang],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/arrivals', { params: { path: { business_id: businessId }, query: { lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ['shop-arrivals', businessId] });
  const first = list.data?.pages[0];
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} onRetry={() => void list.refetch()} /> : null}
      {first && manage ? (first.can_post ? <Composer businessId={businessId} onDone={refresh} /> : <Banner>{t('arrivals.shop.needVerified')}</Banner>) : null}
      {first && items.length === 0 ? <Muted>{t('arrivals.shop.empty')}</Muted> : null}
      {items.length ? <Muted>{t('arrivals.shop.interestNote')}</Muted> : null}
      {items.map((i) => <Row key={i.arrival.id} businessId={businessId} item={i} manage={manage} onChange={refresh} />)}
      {list.hasNextPage ? <Button variant="secondary" title={t('arrivals.loadMore')} onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
