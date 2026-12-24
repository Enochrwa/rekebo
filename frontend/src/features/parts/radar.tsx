'use client';

import { unwrap, type components } from '@rekebo/api-client';
import type { PartGradeCode } from '@rekebo/validators';
import { useInfiniteQuery, useMutation } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { OrderForm } from './order-form';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { CategorySelect, Confirmed, GradeSelect, input, label, ModelPicker, Problem, type Model } from './common';

type Found = components['schemas']['FoundPartOut'];
const REASONS = ['out_of_stock', 'wrong_price', 'wrong_model', 'no_answer'] as const;
type Sort = 'fresh' | 'price';

interface Asked {
  model_id?: string;
  category_id?: string;
  q?: string;
  grade?: PartGradeCode[];
  in_stock: boolean;
  sort: Sort;
}

export function PartsRadar({ businessId }: { businessId: string }) {
  const tt = useTranslations('parts');
  const tr = useTranslations();
  const auth = useAuthManager();
  const lang = useLocale() as 'en';
  const [model, setModel] = useState<Model[]>([]);
  const [category, setCategory] = useState('');
  const [q, setQ] = useState('');
  const [grade, setGrade] = useState<PartGradeCode | ''>('');
  const [inStock, setInStock] = useState(true);
  const [sort, setSort] = useState<Sort>('fresh');
  const [asked, setAsked] = useState<Asked | null>(null);
  const ts = useTranslations('partOrders');
  const [picked, setPicked] = useState<Found[]>([]);

  const results = useInfiniteQuery({
    queryKey: ['biz', businessId, 'parts-search', asked, lang],
    enabled: asked !== null,
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/parts-search', { params: { path: { business_id: businessId }, query: { ...asked!, lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });

  const ready = !!(model[0] || category || q.trim());
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready) return;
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
  const items = results.data?.pages.flatMap((p) => p.items) ?? [];
  const toggle = (part: Found) =>
    setPicked((now) => (now.some((x) => x.id === part.id) ? now.filter((x) => x.id !== part.id) : [...now.filter((x) => x.supplier.business_id !== part.supplier.business_id), part].slice(0, 5)));
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('findTitle')}</h1>
      <p className="text-sm text-gray-600">{tt('findIntro')}</p>
      <form onSubmit={submit} className="space-y-3">
        <ModelPicker chosen={model} onChange={setModel} max={1} />
        <CategorySelect value={category} onChange={setCategory} any />
        <label className={label}>{tt('query')}<input className={input} value={q} maxLength={60} onChange={(e) => setQ(e.target.value)} /></label>
        <GradeSelect value={grade} onChange={setGrade} any />
        <label className={label}>{tt('sort')}
          <select className={input} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
            <option value="fresh">{tt('sortFresh')}</option>
            <option value="price">{tt('sortPrice')}</option>
          </select>
        </label>
        <Checkbox label={tt('inStockOnly')} checked={inStock} onChange={(e) => setInStock(e.target.checked)} />
        {ready ? null : <p className="text-sm text-gray-600">{tt('needTarget')}</p>}
        <Button type="submit" disabled={!ready} loading={results.isFetching && !results.isFetchingNextPage}>{tt('search')}</Button>
      </form>
      <Problem error={results.error} />
      {results.isSuccess && items.length === 0 ? <Alert>{tt('noResults')} {tt('noResultsHint')}</Alert> : null}
      <ul className="space-y-3" aria-label={tr('parts.findTitle')}>
        {items.map((p) => <Result key={p.id} part={p} businessId={businessId} picked={picked.some((x) => x.id === p.id)} full={picked.length >= 5} onPick={() => toggle(p)} />)}
      </ul>
      {asked && results.isSuccess ? (
        <OrderForm
          key={`${picked[0]?.category_id ?? asked.category_id ?? ''}`}
          businessId={businessId}
          categoryId={picked[0]?.category_id ?? asked.category_id ?? ''}
          modelId={asked.model_id}
          partIds={picked.map((p) => p.id)}
          defaultTitle={picked[0]?.title ?? [model[0]?.name, asked.q].filter(Boolean).join(' ')}
          hint={picked.length ? ts('askSelected', { count: picked.length }) : ts('askAuto')}
          onSent={() => setPicked([])}
        />
      ) : null}
      {results.hasNextPage ? <Button variant="secondary" loading={results.isFetchingNextPage} onClick={() => void results.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
    </main>
  );
}

const digits = (phone: string) => phone.replace(/\D/g, '');

function Result({ part, businessId, picked, full, onPick }: { part: Found; businessId: string; picked: boolean; full: boolean; onPick: () => void }) {
  const ts = useTranslations('partOrders');
  const tt = useTranslations('parts');
  const tq = useTranslations('quotes');
  const tr = useTranslations();
  const auth = useAuthManager();
  const report = useMutation({
    mutationFn: async (reason: (typeof REASONS)[number]) =>
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/parts-search/{part_id}/report', { params: { path: { business_id: businessId, part_id: part.id } }, body: { reason } })),
  });
  const s = part.supplier;
  const whatsapp = s.whatsapp_phone ?? s.contact_phone;
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <div className="flex items-start justify-between gap-2">
        <h2 className="font-semibold">{part.title}</h2>
        <p className="shrink-0 font-semibold">{money(part.price, part.currency)}</p>
      </div>
      <p className="text-sm">{tq(`grades.${part.part_grade}`)} · {part.stock_qty > 0 ? tt('inStock', { count: part.stock_qty }) : tt('outOfStock')} · {part.warranty_days ? tt('warranty', { days: part.warranty_days }) : tt('noWarranty')}</p>
      <p className={`text-sm ${part.freshness === 'stale' ? 'text-danger' : 'text-gray-600'}`}><Confirmed at={part.last_confirmed_at} /> · {tr(`freshness.short.${part.freshness}`)}</p>
      {part.models.length ? <p className="text-sm text-gray-600">{tt('fits', { models: part.models.map((m) => m.name).join(', ') })}</p> : null}
      {part.reported > 0 ? <Alert kind="error">{tt('reportedBy', { count: part.reported })}</Alert> : null}
      <p className="text-sm">
        <a className="font-medium text-teal-700 underline" href={`/${s.slug}`}>{s.name}</a> · {tr(`duka.tier.${s.verification_tier}` as never)}
        {s.area_name ? ` · ${s.area_name}` : ''}{s.distance_m != null ? ` · ${tt('away', { km: (s.distance_m / 1000).toFixed(1) })}` : ''}
        {' · '}{s.delivers ? tt('delivers') : tt('pickup')}{s.delivery_note ? ` (${s.delivery_note})` : ''}
      </p>
      <div className="flex flex-wrap gap-4 text-sm font-semibold">
        {s.contact_phone ? <a className="flex min-h-12 items-center text-teal-700 underline" href={`tel:${s.contact_phone}`}>{tt('call')}</a> : null}
        {whatsapp ? <a className="flex min-h-12 items-center text-teal-700 underline" target="_blank" rel="noreferrer" href={`https://wa.me/${digits(whatsapp)}?text=${encodeURIComponent(tt('whatsappText', { title: part.title }))}`}>WhatsApp</a> : null}
      </div>
      {part.answer_rate ? <p className="text-sm text-gray-600">{ts('answers', part.answer_rate)}</p> : null}
      <Checkbox label={ts('select')} checked={picked} disabled={!picked && full} onChange={onPick} />
      {report.isSuccess ? <Alert kind="success">{tt('reportSent')}</Alert> : (
        <details className="text-sm">
          <summary className="min-h-12 cursor-pointer content-center">{tt('reportPrompt')}</summary>
          <div className="flex flex-wrap gap-2">
            {REASONS.map((r) => <Button key={r} variant="ghost" className="w-auto" disabled={report.isPending} onClick={() => report.mutate(r)}>{tt(`report.${r}`)}</Button>)}
          </div>
          <Problem error={report.error} />
        </details>
      )}
    </li>
  );
}
