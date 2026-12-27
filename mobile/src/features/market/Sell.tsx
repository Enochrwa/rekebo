import type { components } from '@rekebo/api-client';
import { FRESH_CHECKS, LISTING_GRADES, supportedGrade, type DeviceChecks, type ListingGrade } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { newKey } from '@/features/parts/common';
import { money } from '@/features/quotes/model';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { ChecksFields, GradePair, type ShopListing } from './common';

type Body = components['schemas']['ListingIn'];
const digits = (v: string) => v.replace(/\D/g, '');

export function SellScreen({ businessId, device }: { businessId: string; device?: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path } })) });
  const role = shop.data?.my_role;
  const manage = role === 'owner' || role === 'manager';
  const inspector = (manage || role === 'technician') && (shop.data?.verification_tier === 'verified' || shop.data?.verification_tier === 'trusted');
  const [editing, setEditing] = useState<ShopListing | 'new' | null>(device ? 'new' : null);
  const key = ['biz', businessId, 'listings'];
  const list = useInfiniteQuery({
    queryKey: [...key, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/listings', { params: { path, query: { lang: locale as 'en', ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const done = () => { setEditing(null); void qc.invalidateQueries({ queryKey: key }); };
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{tt('market.sellTitle')}</Heading>
      {editing ? (
        <ListingForm key={editing === 'new' ? 'new' : editing.id} businessId={businessId} listing={editing === 'new' ? null : editing} initialDevice={editing === 'new' ? (device ?? '') : ''} onDone={done} onCancel={() => setEditing(null)} />
      ) : manage ? <Button title={tt('market.add')} testID="add-listing" onPress={() => setEditing('new')} /> : null}
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={tt('market.noListings')} /> : null}
      {items.map((l) => <Row key={l.id} businessId={businessId} listing={l} manage={manage} inspector={inspector} onEdit={() => setEditing(l)} onChanged={done} />)}
      {list.hasNextPage ? <Button title={tt('market.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

function Row({ businessId, listing: l, manage, inspector, onEdit, onChanged }: {
  businessId: string; listing: ShopListing; manage: boolean; inspector: boolean; onEdit: () => void; onChanged: () => void;
}) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const [code, setCode] = useState<string | null>(null);
  const [inspecting, setInspecting] = useState<DeviceChecks | null>(null);
  const params = { path: { business_id: businessId, listing_id: l.id } };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  const post = (verb: 'publish' | 'confirm' | 'withdraw') =>
    act.mutate(() => call(auth.client.POST(`/v1/businesses/{business_id}/listings/{listing_id}/${verb}`, { params })));
  const open = l.status === 'draft' || l.status === 'published';
  return (
    <Card testID={`mine-${l.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{l.title}</Text>
        <Muted>{`${money(l.price, l.currency)}, ${tt(`market.status.${l.status}`)}`}</Muted>
        <GradePair listing={l} />
        {l.expired ? <Banner kind="error">{tt('market.expired')}</Banner> : null}
        {l.hidden ? <Banner kind="error">{tt('market.hidden')}</Banner> : null}
        {l.status === 'sold' && l.device_id ? <Banner kind={l.sale_verified ? 'success' : 'info'}>{tt(l.sale_verified ? 'market.verifiedSale' : 'market.awaitingBuyer')}</Banner> : null}
        {code ? <Banner kind="success">{`${tt('market.handover', { code })}. ${tt('market.handoverHint')}`}</Banner> : null}
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {manage && l.status === 'published' ? <Button title={tt('market.stillThere')} testID="confirm" onPress={() => post('confirm')} /> : null}
        {manage && (l.status === 'draft' || l.status === 'withdrawn') ? <Button title={tt('market.publish')} testID="publish" onPress={() => post('publish')} /> : null}
        {manage && l.status === 'published' ? (
          <Button title={tt('market.sold')} variant="secondary" testID="sold" loading={act.isPending} onPress={() => act.mutate(async () => {
            const out = await call(auth.client.POST('/v1/businesses/{business_id}/listings/{listing_id}/sold', { params }));
            setCode(out.handover_code ?? null);
          })} />
        ) : null}
        {manage && l.status === 'sold' && l.held_by_me && !l.sale_verified ? (
          <Button title={tt('market.newCode')} variant="secondary" onPress={() => act.mutate(async () => {
            setCode((await call(auth.client.POST('/v1/businesses/{business_id}/listings/{listing_id}/handover-code', { params }))).handover_code);
          })} />
        ) : null}
        {manage && open ? <Button title={tt('market.edit')} variant="ghost" onPress={onEdit} /> : null}
        {manage && open ? <Button title={tt('market.withdraw')} variant="ghost" onPress={() => post('withdraw')} /> : null}
        {inspector && open && !inspecting ? <Button title={tt('market.inspect')} variant="ghost" testID="inspect" onPress={() => setInspecting({ ...FRESH_CHECKS })} /> : null}
        {inspecting ? (
          <>
            <ChecksFields value={inspecting} onChange={setInspecting} />
            <Button title={tt('market.saveInspection')} testID="save-inspection" loading={act.isPending} onPress={() => act.mutate(async () => {
              await call(auth.client.POST('/v1/businesses/{business_id}/listings/{listing_id}/inspection', { params, body: inspecting }));
              setInspecting(null);
            })} />
            <Button title={tt('market.cancel')} variant="ghost" onPress={() => setInspecting(null)} />
          </>
        ) : null}
      </View>
    </Card>
  );
}

function ListingForm({ businessId, listing, initialDevice, onDone, onCancel }: { businessId: string; listing: ShopListing | null; initialDevice: string; onDone: () => void; onCancel: () => void }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const categories = useQuery({ queryKey: ['categories', locale], queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang: locale as 'en' } } })) });
  type Node = NonNullable<typeof categories.data>[number];
  const flat = (nodes: Node[]): Node[] => nodes.flatMap((n) => [n, ...flat(n.children ?? [])]);
  const kinds = flat(categories.data ?? []).filter((c) => c.kind === 'device' && !c.children?.length);
  const mine = useQuery({ queryKey: ['my-devices-pick'], queryFn: () => call(auth.client.GET('/v1/me/devices', { params: { query: {} } })) });
  const [device, setDevice] = useState(listing?.device_id ?? initialDevice);
  const [category, setCategory] = useState(listing?.category_id ?? '');
  const [title, setTitle] = useState(listing?.title ?? '');
  const [price, setPrice] = useState(listing ? String(listing.price) : '');
  const [warranty, setWarranty] = useState(listing ? String(listing.warranty_days) : '0');
  const [checks, setChecks] = useState<DeviceChecks>((listing?.declared.checks as DeviceChecks | undefined) ?? { ...FRESH_CHECKS });
  const [chosen, setGrade] = useState<ListingGrade | null>(listing?.declared.grade ?? null);
  const [defects, setDefects] = useState(listing?.defects ?? '');
  const [parts, setParts] = useState(listing?.parts_replaced ?? '');
  const [about, setAbout] = useState(listing?.description ?? '');
  const [photos, setPhotos] = useState<Photo[]>(listing?.photos.map((p) => ({ id: p.id, uri: p.variants['w480']?.url ?? Object.values(p.variants)[0]?.url ?? '' })) ?? []);
  const intent = useRef({ for: '', key: '' });
  const [model, setModel] = useState(listing?.device_model_id ?? '');
  const best = supportedGrade(checks);
  const grade = chosen && chosen >= best ? chosen : best;
  const linked = mine.data?.items.find((d) => d.id === device);
  const categoryId = linked?.category_id ?? category;
  const models = useQuery({
    queryKey: ['device-models', categoryId], enabled: !!categoryId && !device,
    queryFn: () => call(auth.client.GET('/v1/device-models', { params: { query: { category_id: categoryId } } })),
  });
  const save = useMutation({
    mutationFn: () => {
      const body: Body = {
        category_id: categoryId, title, price: Number(price), declared_grade: grade, checks,
        defects, parts_replaced: parts, description: about, warranty_days: Number(warranty || 0),
        device_id: device || null, device_model_id: model || null, photo_ids: photos.map((p) => p.id),
      };
      if (listing) return call(auth.client.PUT('/v1/businesses/{business_id}/listings/{listing_id}', { params: { path: { business_id: businessId, listing_id: listing.id } }, body }));
      const what = JSON.stringify(body);
      if (intent.current.for !== what) intent.current = { for: what, key: newKey() };
      return call(auth.client.POST('/v1/businesses/{business_id}/listings', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': intent.current.key } }, body }));
    },
    onSuccess: onDone,
  });
  return (
    <View style={{ gap: 12 }}>
      <Muted>{`${tt('market.passportDevice')}. ${tt('market.passportHint')}`}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
        <Chip label={tt('market.noPassport')} selected={!device} onPress={() => setDevice('')} />
        {mine.data?.items.map((d) => <Chip key={d.id} label={`${[d.brand, d.model_name].filter(Boolean).join(' ') || d.category} (${d.public_code})`} selected={device === d.id} testID={`device-${d.id}`} onPress={() => setDevice(d.id)} />)}
        {listing?.device_id && !mine.data?.items.some((d) => d.id === listing.device_id) ? <Chip label={listing.title} selected={device === listing.device_id} onPress={() => setDevice(listing.device_id!)} /> : null}
      </View>
      {!linked ? (
        <>
          <Muted>{tt('market.category')}</Muted>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
            {kinds.map((c) => <Chip key={c.id} label={c.name} selected={category === c.id} testID={`category-${c.slug}`} onPress={() => { setCategory(c.id); setModel(''); }} />)}
          </View>
        </>
      ) : null}
      {!device && Array.isArray(models.data) && models.data.length > 0 ? (
        <>
          <Muted>{tt('market.model')}</Muted>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
            <Chip label={tt('market.otherModel')} selected={!model} onPress={() => setModel('')} />
            {models.data.map((m) => <Chip key={m.id} label={`${m.brand} ${m.name}`} selected={model === m.id} testID={`model-${m.id}`} onPress={() => setModel(m.id)} />)}
          </View>
        </>
      ) : null}
      <TextField label={tt('market.name')} value={title} onChangeText={setTitle} maxLength={120} testID="listing-title" />
      <TextField label={tt('market.price')} value={price} onChangeText={(v) => setPrice(digits(v))} keyboardType="number-pad" testID="listing-price" />
      <TextField label={tt('market.warrantyDays')} value={warranty} onChangeText={(v) => setWarranty(digits(v))} keyboardType="number-pad" />
      <ChecksFields value={checks} onChange={setChecks} />
      <Muted>{`${tt('market.yourGrade')}. ${tt('market.supports', { grade: best.toUpperCase() })}`}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
        {LISTING_GRADES.filter((g) => g >= best).map((g) => <Chip key={g} label={tt('market.gradeN', { grade: g.toUpperCase() })} selected={grade === g} testID={`your-grade-${g}`} onPress={() => setGrade(g)} />)}
      </View>
      <TextField label={tt('market.defects')} value={defects} onChangeText={setDefects} multiline maxLength={300} />
      <TextField label={tt('market.partsReplaced')} value={parts} onChangeText={setParts} maxLength={300} />
      <TextField label={tt('market.about')} value={about} onChangeText={setAbout} multiline maxLength={1000} />
      <Muted>{tt('market.photoHint')}</Muted>
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="listing_photo" max={8} label={tt('market.photos')} />
      {save.error ? <ErrorBanner error={save.error} /> : null}
      <Button title={listing ? tt('market.saveChanges') : tt('market.save')} testID="save-listing" loading={save.isPending} disabled={!categoryId || !price || title.trim().length < 5} onPress={() => save.mutate()} />
      <Button title={tt('market.cancel')} variant="ghost" onPress={onCancel} />
    </View>
  );
}
