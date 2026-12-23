import type { components } from '@rekebo/api-client';
import { parsePriceList, type PartGradeCode } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, TextField, useTheme } from '@/ui';
import { CategoryChips, daysSince, GradeChips, ModelPicker, newKey, type Model } from './common';

type Supplier = components['schemas']['SupplierOut'];
type Part = components['schemas']['PartOut'];

/** One key per thing being sent: a retry after a dropped connection must not add it twice. */
function useIntentKey() {
  const intent = useRef({ for: '', key: '' });
  return (what: string) => {
    if (intent.current.for !== what) intent.current = { for: what, key: newKey() };
    return intent.current.key;
  };
}
const digits = (v: string) => v.replace(/\D/g, '');

export function SupplierScreen({ businessId }: { businessId: string }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const path = { business_id: businessId };
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path } })) });
  const profile = useQuery({ queryKey: ['biz', businessId, 'supplier'], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/supplier', { params: { path } })) });
  const status = profile.data?.status;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('parts.supplierTitle')}</Heading>
      <Muted>{t('parts.supplierIntro')}</Muted>
      {profile.isPending ? <Loading /> : null}
      {profile.isError ? <RetryBlock error={profile.error} hasCache={!!profile.data} onRetry={() => void profile.refetch()} /> : null}
      {profile.data ? <Application businessId={businessId} current={profile.data} owner={shop.data?.my_role === 'owner'} /> : null}
      {status === 'pending' || status === 'approved' || status === 'suspended' ? <PartsList businessId={businessId} /> : null}
      {status === 'approved' ? <Demand businessId={businessId} /> : null}
    </ScrollView>
  );
}

function Application({ businessId, current, owner }: { businessId: string; current: Supplier; owner: boolean }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [about, setAbout] = useState(current.about ?? '');
  const [delivers, setDelivers] = useState(current.delivers ?? false);
  const [note, setNote] = useState(current.delivery_note ?? '');
  const save = useMutation({
    mutationFn: () => call(auth.client.PUT('/v1/businesses/{business_id}/supplier', { params: { path: { business_id: businessId } }, body: { about, delivers, delivery_note: note } })),
    onSuccess: (data) => qc.setQueryData(['biz', businessId, 'supplier'], data),
  });
  const status = current.status;
  return (
    <View style={{ gap: 8 }}>
      {status !== 'none' ? (
        <Banner kind={status === 'approved' ? 'success' : status === 'pending' ? 'info' : 'error'}>
          {[tt(`parts.status.${status}`), current.reason ? tt(`parts.reason.${current.reason}`) : ''].filter(Boolean).join(' ')}
        </Banner>
      ) : null}
      {owner ? (
        <>
          <TextField label={t('parts.about')} value={about} onChangeText={setAbout} multiline maxLength={300} testID="about" />
          <SwitchRow label={t('parts.iDeliver')} value={delivers} onValueChange={setDelivers} />
          <TextField label={t('parts.deliveryNote')} value={note} onChangeText={setNote} maxLength={160} />
          {save.error ? <ErrorBanner error={save.error} /> : null}
          <Button title={status === 'none' || status === 'rejected' ? t('parts.apply') : t('parts.saveDetails')} testID="apply" disabled={about.trim().length < 10} loading={save.isPending} onPress={() => save.mutate()} />
        </>
      ) : status === 'none' ? <Muted>{t('parts.ownerOnly')}</Muted> : null}
    </View>
  );
}

function PartsList({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [stale, setStale] = useState(false);
  const [editing, setEditing] = useState<Part | 'new' | null>(null);
  const [importing, setImporting] = useState(false);
  const key = ['biz', businessId, 'parts'];
  const path = { business_id: businessId };
  const list = useInfiniteQuery({
    queryKey: [...key, stale, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/parts', { params: { path, query: { stale, lang: locale, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: refresh });
  const all = useMutation({ mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/parts/confirm-all', { params: { path } })), onSuccess: refresh });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <View style={{ gap: 12 }}>
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 18 }}>{t('parts.listTitle')}</Text>
      {editing ? (
        <PartForm key={editing === 'new' ? 'new' : editing.id} businessId={businessId} part={editing === 'new' ? null : editing} onDone={() => { setEditing(null); void refresh(); }} onCancel={() => setEditing(null)} />
      ) : (
        <Button title={t('parts.addPart')} testID="add-part" onPress={() => setEditing('new')} />
      )}
      <Button title={t('parts.confirmAll')} variant="secondary" testID="confirm-all" disabled={items.length === 0} loading={all.isPending} onPress={() => all.mutate()} />
      {all.data ? <Banner kind="success">{tt('parts.confirmedAll', { count: all.data.confirmed })}</Banner> : null}
      <SwitchRow label={t('parts.staleOnly')} value={stale} onValueChange={setStale} />
      {list.error || act.error || all.error ? <ErrorBanner error={list.error ?? act.error ?? all.error} /> : null}
      {list.isSuccess && items.length === 0 ? <Muted>{t('parts.emptyList')}</Muted> : null}
      {items.map((p) => {
        const days = daysSince(p.last_confirmed_at);
        return (
          <Card key={p.id} testID={`own-${p.id}`}>
            <View style={{ gap: 6 }}>
              <Text style={{ color: th.text, fontWeight: '700' }}>{`${p.title} · ${money(p.price)}`}</Text>
              <Muted>{`${p.category_name} · ${p.stock_qty > 0 ? tt('parts.inStock', { count: p.stock_qty }) : t('parts.outOfStock')}${p.sku ? ` · ${p.sku}` : ''}`}</Muted>
              <Muted>{`${days === 0 ? t('parts.confirmedToday') : tt('parts.confirmedAgo', { days })} · ${tt(`freshness.short.${p.freshness}`)}`}</Muted>
              {p.reports.length ? <Banner kind="error">{tt('parts.reports', { reasons: p.reports.map((r) => tt(`parts.report.${r}`)).join(', ') })}</Banner> : null}
              <Button title={t('parts.confirm')} testID={`confirm-${p.id}`} onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/parts/{part_id}/confirm', { params: { path: { ...path, part_id: p.id } }, body: {} })))} />
              <Button title={t('parts.edit')} variant="ghost" testID={`edit-${p.id}`} onPress={() => setEditing(p)} />
              <Button title={t('parts.archive')} variant="ghost" testID={`archive-${p.id}`} onPress={() => act.mutate(() => call(auth.client.DELETE('/v1/businesses/{business_id}/parts/{part_id}', { params: { path: { ...path, part_id: p.id } } })))} />
            </View>
          </Card>
        );
      })}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      <Button title={t('parts.importTitle')} variant="secondary" testID="open-import" onPress={() => setImporting((v) => !v)} />
      {importing ? <Import businessId={businessId} onDone={refresh} /> : null}
    </View>
  );
}

function PartForm({ businessId, part, onDone, onCancel }: { businessId: string; part: Part | null; onDone: () => void; onCancel: () => void }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const keyFor = useIntentKey();
  const [category, setCategory] = useState(part?.category_id ?? '');
  const [title, setTitle] = useState(part?.title ?? '');
  const [brand, setBrand] = useState(part?.brand ?? '');
  const [sku, setSku] = useState(part?.sku ?? '');
  const [grade, setGrade] = useState<PartGradeCode | ''>(part?.part_grade ?? 'oem');
  const [price, setPrice] = useState(part ? String(part.price) : '');
  const [stock, setStock] = useState(part ? String(part.stock_qty) : '1');
  const [warranty, setWarranty] = useState(part ? String(part.warranty_days) : '0');
  const [models, setModels] = useState<Model[]>(part?.models ?? []);
  const save = useMutation({
    mutationFn: () => {
      const body = { category_id: category, title, brand: brand || null, sku: sku || null, part_grade: grade || ('oem' as const), price: Number(price), stock_qty: Number(stock || 0), warranty_days: Number(warranty || 0), model_ids: models.map((m) => m.id) };
      const path = { business_id: businessId };
      return part
        ? call(auth.client.PUT('/v1/businesses/{business_id}/parts/{part_id}', { params: { path: { ...path, part_id: part.id } }, body }))
        : call(auth.client.POST('/v1/businesses/{business_id}/parts', { params: { path, header: { 'Idempotency-Key': keyFor(JSON.stringify(body)) } }, body }));
    },
    onSuccess: onDone,
  });
  const ready = !!category && title.trim().length >= 3 && Number(price) > 0;
  return (
    <Card testID="part-form">
      <View style={{ gap: 10 }}>
        <CategoryChips value={category} onChange={setCategory} />
        <TextField label={t('parts.name')} value={title} onChangeText={setTitle} maxLength={120} testID="part-title" />
        <ModelPicker chosen={models} onChange={setModels} />
        <GradeChips value={grade} onChange={setGrade} />
        <TextField label={t('parts.price')} value={price} onChangeText={(v) => setPrice(digits(v))} keyboardType="number-pad" testID="part-price" />
        <TextField label={t('parts.stock')} value={stock} onChangeText={(v) => setStock(digits(v))} keyboardType="number-pad" />
        <TextField label={t('parts.warrantyDays')} value={warranty} onChangeText={(v) => setWarranty(digits(v))} keyboardType="number-pad" />
        <TextField label={t('parts.brand')} value={brand} onChangeText={setBrand} maxLength={60} />
        <TextField label={t('parts.sku')} value={sku} onChangeText={setSku} maxLength={40} autoCapitalize="characters" />
        {save.error ? <ErrorBanner error={save.error} /> : null}
        <Button title={t('parts.save')} testID="save-part" disabled={!ready} loading={save.isPending} onPress={() => save.mutate()} />
        <Button title={t('parts.cancel')} variant="ghost" onPress={onCancel} />
      </View>
    </Card>
  );
}

function Import({ businessId, onDone }: { businessId: string; onDone: () => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const keyFor = useIntentKey();
  const [category, setCategory] = useState('');
  const [grade, setGrade] = useState<PartGradeCode | ''>('oem');
  const [models, setModels] = useState<Model[]>([]);
  const [text, setText] = useState('');
  const parsed = parsePriceList(text, grade || 'oem');
  const run = useMutation({
    mutationFn: () => {
      const rows = parsed.rows.map((r) => ({ ...r, category_id: category, warranty_days: 0, model_ids: models.map((m) => m.id) }));
      return call(auth.client.POST('/v1/businesses/{business_id}/parts/import', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': keyFor(JSON.stringify(rows)) } }, body: { rows } }));
    },
    onSuccess: () => { setText(''); onDone(); },
  });
  const ready = !!category && parsed.rows.length > 0 && parsed.errors.length === 0;
  return (
    <View style={{ gap: 10 }}>
      <Muted>{t('parts.importHelp')}</Muted>
      <CategoryChips value={category} onChange={setCategory} />
      <GradeChips value={grade} onChange={setGrade} />
      <ModelPicker chosen={models} onChange={setModels} />
      <TextField label={t('parts.importText')} value={text} onChangeText={(v) => { setText(v); run.reset(); }} multiline autoCorrect={false} testID="import-text" />
      {parsed.errors.slice(0, 5).map((e) => <Banner key={e.line} kind="error">{tt('parts.importLine', { line: e.line, problem: tt(`parts.importProblem.${e.problem}`) })}</Banner>)}
      {parsed.rows.length ? <Muted>{tt('parts.importReady', { count: parsed.rows.length })}</Muted> : null}
      {run.error ? <ErrorBanner error={run.error} /> : null}
      {run.data ? <Banner kind="success">{tt('parts.imported', { created: run.data.created, updated: run.data.updated })}</Banner> : null}
      <Button title={t('parts.importRun')} testID="import-run" disabled={!ready} loading={run.isPending} onPress={() => run.mutate()} />
    </View>
  );
}

function Demand({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const demand = useQuery({
    queryKey: ['biz', businessId, 'parts-demand', locale],
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/parts-demand', { params: { path: { business_id: businessId }, query: { lang: locale } } })),
  });
  return (
    <View style={{ gap: 6 }}>
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 18 }}>{t('parts.demandTitle')}</Text>
      <Muted>{t('parts.demandIntro')}</Muted>
      {demand.data?.length === 0 ? <Muted>{t('parts.demandNone')}</Muted> : null}
      {demand.data?.map((d) => <Text key={`${d.model.id}:${d.category_id}`} style={{ color: th.text }}>{`${d.model.name} · ${d.category_name ?? t('parts.anyCategory')} · ${tt('parts.demandShops', { count: d.shops })}`}</Text>)}
    </View>
  );
}
