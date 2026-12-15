'use client';

import { unwrap } from '@rekebo/api-client';
import { normalisePhone } from '@rekebo/validators';
import { useMutation, useQuery } from '@tanstack/react-query';
import QRCode from 'qrcode';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang, publicClient } from '@/lib/public-client';
import { QuoteFields } from './builder';
import { draftProblem, emptyQuote, money, quoteTotal, toBody } from './lib';

const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3';

function Qr({ url, label }: { url: string; label: string }) {
  const [src, setSrc] = useState('');
  useEffect(() => {
    let alive = true;
    void QRCode.toDataURL(url, { margin: 2, width: 280, errorCorrectionLevel: 'M' }).then((s) => { if (alive) setSrc(s); });
    return () => { alive = false; };
  }, [url]);
  return src ? <img src={src} alt={label} width={280} height={280} className="mx-auto" /> : null;
}

/** A customer is standing at the counter: write the quote, they approve on their own phone. */
export function WalkIn({ businessId }: { businessId: string }) {
  const t = useTranslations();
  const tq = useTranslations('quotes');
  const auth = useAuthManager();
  const client = publicClient();
  const lang = apiLang();
  const [phone, setPhone] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [districtId, setDistrictId] = useState('');
  const [description, setDescription] = useState('');
  const [quote, setQuote] = useState(emptyQuote);
  const [copied, setCopied] = useState(false);
  const attempt = useRef(crypto.randomUUID());

  const options = useQuery({ queryKey: ['request-options'], staleTime: 3_600_000, queryFn: async () => unwrap(await client.GET('/v1/public/request-options', { params: { query: { lang } } })) });
  const districts = useQuery({ queryKey: ['districts'], staleTime: 3_600_000, queryFn: async () => unwrap(await client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang } } })) });
  const e164 = normalisePhone(phone);
  const ready = !!e164 && !!categoryId && description.trim().length >= 10 && draftProblem(quote) === null;

  const create = useMutation({
    mutationFn: async () =>
      unwrap(
        await auth.client.POST('/v1/businesses/{business_id}/walk-ins', {
          params: { path: { business_id: businessId }, header: { 'Idempotency-Key': attempt.current }, query: { lang } },
          body: { ...toBody(quote), customer_phone: e164 as string, category_id: categoryId, district_id: districtId || null, description: description.trim(), send: true },
        }),
      ),
  });
  const out = create.data;
  const reset = () => { create.reset(); setPhone(''); setDescription(''); setQuote(emptyQuote()); attempt.current = crypto.randomUUID(); };

  if (out) {
    return (
      <main className="space-y-4 p-6 pb-16 text-center">
        <h2 className="text-xl font-semibold">{tq('walkIn.showQr')}</h2>
        <p className="text-2xl font-bold">{money(out.quote.total_amount, out.quote.currency)}</p>
        {out.track_url ? <Qr url={out.track_url} label={tq('walkIn.showQr')} /> : null}
        <p className="text-sm text-gray-600">{tq('walkIn.qrHelp')}</p>
        {out.track_url ? <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(out.track_url as string).then(() => setCopied(true))}>{copied ? t('requests.copied') : tq('walkIn.copyLink')}</Button> : null}
        <Link href={`/shop/${businessId}/quotes/${out.quote.id}`} className="block min-h-12 content-center underline">{tq('title')}</Link>
        <Button onClick={reset}>{tq('walkIn.done')}</Button>
      </main>
    );
  }
  const failed = create.isError ? problemRef(create.error) : null;
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-xl font-semibold">{tq('walkIn.title')}</h2>
      <p className="text-sm text-gray-600">{tq('walkIn.intro')}</p>
      <Field label={tq('walkIn.phone')} type="tel" inputMode="tel" autoComplete="off" value={phone} onChange={(e) => setPhone(e.target.value)} />
      <label className="block space-y-1 text-sm font-medium">
        {tq('walkIn.device')}
        <select className={select} value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
          <option value="">{t('requests.choose')}</option>
          {(options.data ?? []).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </label>
      <label className="block space-y-1 text-sm font-medium">
        {tq('walkIn.describe')}
        <textarea className="min-h-24 w-full rounded-lg border border-gray-300 p-3 text-base font-normal" maxLength={600} value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      <label className="block space-y-1 text-sm font-medium">
        {tq('walkIn.district')}
        <select className={select} value={districtId} onChange={(e) => setDistrictId(e.target.value)}>
          <option value="">—</option>
          {(districts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </label>
      <QuoteFields value={quote} onChange={setQuote} />
      {failed ? <Alert kind="error">{t(failed.key, failed.values)}</Alert> : null}
      <Button disabled={!ready} loading={create.isPending} onClick={() => create.mutate()}>{tq('walkIn.create')} · {money(quoteTotal(quote))}</Button>
    </main>
  );
}
