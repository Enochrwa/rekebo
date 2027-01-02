'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { Thread } from './thread';

export function ShopThread({ businessId, conversationId }: { businessId: string; conversationId: string }) {
  const t = useTranslations('chat');
  return (
    <main className="rk-page">
      <Link href={`/shop/${businessId}/messages`} className="text-sm text-teal-700 underline">{t('back')}</Link>
      <Thread side={{ kind: 'shop', businessId }} conversationId={conversationId} />
    </main>
  );
}

export function MyThread({ conversationId }: { conversationId: string }) {
  const t = useTranslations('chat');
  return (
    <main className="rk-page">
      <Link href="/me/messages" className="text-sm text-teal-700 underline">{t('back')}</Link>
      <Thread side={{ kind: 'customer' }} conversationId={conversationId} />
    </main>
  );
}
