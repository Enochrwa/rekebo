'use client';

import type { components } from '@rekebo/api-client';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState, type ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useOpenChat } from '@/features/conversations/customer-chat';
import { siteUrl } from '@/lib/env';

export type RequestData = components['schemas']['RequestOut'];
/** No more answers or cancelling: closed by the customer, by time, or settled by an approved quote. */
export const isClosed = (status: string) => status === 'cancelled' || status === 'expired' || status === 'approved';
export const waLink = (phone: string) => `https://wa.me/${phone.replace(/\D/g, '')}`;
export const km = (m: number) => (m / 1000).toFixed(1);

export function Photos({ photos }: { photos: RequestData['photos'] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {photos.map((p) => {
        const variant = (p.variants['w480'] ?? Object.values(p.variants)[0]) as { url?: string } | undefined;
        return variant?.url ? (
          <li key={p.id}><img src={variant.url} alt="" className="size-24 rounded-lg object-cover" /></li>
        ) : null;
      })}
    </ul>
  );
}

/** One request as its owner sees it: status, then the shops (those who can help first). */
export function RequestView({ data, onCancel, cancelling, extra }: { data: RequestData; onCancel: () => void; cancelling?: boolean; extra?: ReactNode }) {
  const t = useTranslations();
  const [confirming, setConfirming] = useState(false);
  const [copied, setCopied] = useState(false);
  const closed = isClosed(data.status);
  const openChat = useOpenChat();
  return (
    <main className="mx-auto max-w-md space-y-5 p-6 pb-16">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{data.category_name}</h1>
        <p className="text-sm text-gray-600">
          {data.district_name} · {t(`requests.urgencyOptions.${data.urgency}`)}
          {data.fault_code ? ` · ${t(`requests.faults.${data.fault_code}`)}` : ''}
        </p>
      </header>
      <Alert kind={data.status === 'matched' || data.status === 'approved' ? 'success' : 'info'}>
        <strong>{t(`requests.status.${data.status}`)}</strong>
        {data.status === 'matched' ? ` · ${t('requests.sentTo', { count: data.recipient_count })}` : ''}
      </Alert>
      {data.status === 'unmatched' ? (
        <p>{t('requests.unmatchedHelp')} <Link href="/find" className="underline">{t('requests.findShops')}</Link></p>
      ) : null}
      <p className="whitespace-pre-wrap">{data.description}</p>
      <Photos photos={data.photos} />
      {extra}

      {data.shops.length > 0 ? (
        <section aria-labelledby="shops-h" className="space-y-2">
          <h2 id="shops-h" className="text-lg font-semibold">{t('requests.shops')}</h2>
          <ul className="space-y-2">
            {data.shops.map((s) => (
              <li key={s.business_id} className={`space-y-2 rounded-lg border p-3 ${s.status === 'interested' ? 'border-teal-600 bg-teal-50' : 'border-gray-200'}`}>
                <p className="font-semibold">{s.name}</p>
                <p className="text-sm text-gray-600">
                  {t(`duka.tier.${s.verification_tier}`)} · {t(`requests.shopStatus.${s.status}`)}
                  {s.distance_m != null ? ` · ${t('requests.distance', { km: km(s.distance_m) })}` : ''}
                </p>
                <div className="flex flex-wrap gap-3 text-sm font-semibold">
                  <Link href={`/${s.slug}`} className="min-h-12 content-center underline">{t('requests.viewShop')}</Link>
                  {openChat && s.status !== 'declined' ? <button type="button" className="min-h-12 underline" aria-label={t('chat.messageShop', { shop: s.name })} onClick={() => openChat(s.business_id)}>{t('chat.messageAction')}</button> : null}
                  {s.contact_phone ? <a href={`tel:${s.contact_phone}`} className="min-h-12 content-center underline">{t('requests.call')}</a> : null}
                  {s.whatsapp_phone ? <a href={waLink(s.whatsapp_phone)} rel="noopener" className="min-h-12 content-center underline">{t('requests.whatsapp')}</a> : null}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(`${siteUrl()}/track/${data.track_token}`).then(() => setCopied(true))}>
        {copied ? t('requests.copied') : t('requests.copyLink')}
      </Button>
      {closed ? null : confirming ? (
        <div className="space-y-2">
          <p>{t('requests.cancelConfirm')}</p>
          <Button variant="danger" loading={cancelling ?? false} onClick={onCancel}>{t('requests.cancel')}</Button>
          <Button variant="secondary" onClick={() => setConfirming(false)}>{t('requests.keep')}</Button>
        </div>
      ) : (
        <Button variant="ghost" onClick={() => setConfirming(true)}>{t('requests.cancel')}</Button>
      )}
    </main>
  );
}
