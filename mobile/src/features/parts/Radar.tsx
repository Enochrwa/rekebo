import type { components } from '@rekebo/api-client';
import type { PartGradeCode } from '@rekebo/validators';
import { useInfiniteQuery, useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { Linking, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, ErrorBanner, Heading, Muted, SwitchRow, TextField, useTheme } from '@/ui';
import { OrderForm } from './OrderForm';
import { togglePick } from './orders-model';
import { CategoryChips, daysSince, GradeChips, ModelPicker, type Model } from './common';

type Found = components['schemas']['FoundPartOut'];
const REASONS = ['out_of_stock', 'wrong_price', 'wrong_model', 'no_answer'] as const;

interface Asked {
  model_id?: string;
  category_id?: string;
  q?: string;
  grade?: PartGradeCode[];
  in_stock: boolean;
  sort: 'fresh' | 'price';
}

export function PartsRadarScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [model, setModel] = useState<Model[]>([]);
  const [category, setCategory] = useState('');
  const [q, setQ] = useState('');
  const [grade, setGrade] = useState<PartGradeCode | ''>('');
  const [inStock, setInStock] = useState(true);
  const [sort, setSort] = useState<'fresh' | 'price'>('fresh');
  const [asked, setAsked] = useState<Asked | null>(null);
  const [picked, setPicked] = useState<Found[]>([]);

  const results = useInfiniteQuery({
    queryKey: ['biz', businessId, 'parts-search', asked, locale],
    enabled: asked !== null,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/parts-search', { params: { path: { business_id: businessId }, query: { ...asked!, lang: locale, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const ready = !!(model[0] || category || q.trim());
  const search = () => {
    setPicked([]);
    setAsked({
      ...(model[0] ? { model_id: model[0].id } : {}),
      ...(category ? { category_id: category } : {}),
      ...(q.trim() ? { q: q.trim() } : {}),
      ...(grade ? { grade: [grade] } : {}),
      in_stock: inStock,
      sort,
    });
  };
  const tt = t as unknown as T;
  const items = results.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('parts.findTitle')}</Heading>
      <Muted>{t('parts.findIntro')}</Muted>
      <ModelPicker chosen={model} onChange={setModel} max={1} />
      <CategoryChips value={category} onChange={setCategory} />
      <TextField label={t('parts.query')} value={q} onChangeText={setQ} maxLength={60} testID="part-query" />
      <GradeChips value={grade} onChange={setGrade} />
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Chip label={t('parts.sortFresh')} selected={sort === 'fresh'} onPress={() => setSort('fresh')} testID="sort-fresh" />
        <Chip label={t('parts.sortPrice')} selected={sort === 'price'} onPress={() => setSort('price')} testID="sort-price" />
      </View>
      <SwitchRow label={t('parts.inStockOnly')} value={inStock} onValueChange={setInStock} />
      {ready ? null : <Muted>{t('parts.needTarget')}</Muted>}
      <Button title={t('parts.search')} testID="part-search" disabled={!ready} loading={results.isFetching && !results.isFetchingNextPage} onPress={search} />
      {results.error ? <ErrorBanner error={results.error} /> : null}
      {results.isSuccess && items.length === 0 ? <Banner>{`${t('parts.noResults')} ${t('parts.noResultsHint')}`}</Banner> : null}
      {items.map((p) => <Result key={p.id} part={p} businessId={businessId} picked={picked.some((x) => x.id === p.id)} onPick={() => setPicked((now) => togglePick(now, p))} />)}
      {asked && results.isSuccess ? (
        <OrderForm
          key={picked[0]?.category_id ?? asked.category_id ?? ''}
          businessId={businessId}
          categoryId={picked[0]?.category_id ?? asked.category_id ?? ''}
          modelId={asked.model_id}
          partIds={picked.map((p) => p.id)}
          defaultTitle={picked[0]?.title ?? [model[0]?.name, asked.q].filter(Boolean).join(' ')}
          hint={picked.length ? tt('partOrders.askSelected', { count: picked.length }) : t('partOrders.askAuto')}
          onSent={() => setPicked([])}
        />
      ) : null}
      {results.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void results.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

function Result({ part, businessId, picked, onPick }: { part: Found; businessId: string; picked: boolean; onPick: () => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const [reporting, setReporting] = useState(false);
  const report = useMutation({
    mutationFn: (reason: (typeof REASONS)[number]) => call(auth.client.POST('/v1/businesses/{business_id}/parts-search/{part_id}/report', { params: { path: { business_id: businessId, part_id: part.id } }, body: { reason } })),
  });
  const s = part.supplier;
  const whatsapp = s.whatsapp_phone ?? s.contact_phone;
  const days = daysSince(part.last_confirmed_at);
  return (
    <Card testID={`part-${part.id}`}>
      <View style={{ gap: 6 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${part.title} · ${money(part.price)}`}</Text>
        <Muted>{`${tt(`quotes.grades.${part.part_grade}`)} · ${part.stock_qty > 0 ? tt('parts.inStock', { count: part.stock_qty }) : t('parts.outOfStock')} · ${part.warranty_days ? tt('parts.warranty', { days: part.warranty_days }) : t('parts.noWarranty')}`}</Muted>
        <Muted>{`${days === 0 ? t('parts.confirmedToday') : tt('parts.confirmedAgo', { days })} · ${tt(`freshness.short.${part.freshness}`)}`}</Muted>
        {part.models.length ? <Muted>{tt('parts.fits', { models: part.models.map((m) => m.name).join(', ') })}</Muted> : null}
        {part.reported > 0 ? <Banner kind="error">{tt('parts.reportedBy', { count: part.reported })}</Banner> : null}
        <Text style={{ color: th.text }}>
          {[s.name, tt(`duka.tier.${s.verification_tier}`), s.area_name, s.distance_m != null ? tt('parts.away', { km: (s.distance_m / 1000).toFixed(1) }) : null, s.delivers ? t('parts.delivers') : t('parts.pickup'), s.delivery_note || null].filter(Boolean).join(' · ')}
        </Text>
        {s.contact_phone ? <Button title={t('parts.call')} testID={`call-${part.id}`} onPress={() => void Linking.openURL(`tel:${s.contact_phone}`)} /> : null}
        {whatsapp ? <Button title="WhatsApp" variant="secondary" testID={`whatsapp-${part.id}`} onPress={() => void Linking.openURL(`https://wa.me/${whatsapp.replace(/\D/g, '')}?text=${encodeURIComponent(tt('parts.whatsappText', { title: part.title }))}`)} /> : null}
        {part.answer_rate ? <Muted>{tt('partOrders.answers', { ...part.answer_rate })}</Muted> : null}
        <SwitchRow label={t('partOrders.select')} value={picked} onValueChange={onPick} />
        {report.isSuccess ? <Banner kind="success">{t('parts.reportSent')}</Banner> : null}
        {!report.isSuccess && !reporting ? <Button title={t('parts.reportPrompt')} variant="ghost" testID={`report-${part.id}`} onPress={() => setReporting(true)} /> : null}
        {!report.isSuccess && reporting ? REASONS.map((r) => <Button key={r} variant="ghost" title={tt(`parts.report.${r}`)} disabled={report.isPending} onPress={() => report.mutate(r)} testID={`reason-${r}`} />) : null}
        {report.error ? <ErrorBanner error={report.error} /> : null}
      </View>
    </Card>
  );
}
