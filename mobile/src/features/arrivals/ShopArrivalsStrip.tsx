import { useQuery } from '@tanstack/react-query';
import { useAuthManager } from '@/auth/auth-provider';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Heading } from '@/ui';
import { ArrivalCard } from './ArrivalCard';

/** Upcoming drops and what is newly on sale, on the shop's own page. Nothing if there is none. */
export function ShopArrivalsStrip({ slug }: { slug: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const lang = locale as Lang;
  const get = (upcoming: boolean) => call(auth.client.GET('/v1/public/businesses/{slug}/arrivals', { params: { path: { slug }, query: { lang, upcoming, limit: 3 } } }));
  const coming = useQuery({ queryKey: ['shop-drops', slug, lang], retry: false, queryFn: () => get(true) });
  const onSale = useQuery({ queryKey: ['shop-new', slug, lang], retry: false, queryFn: () => get(false) });
  const items = [...(coming.data?.items ?? []), ...(onSale.data?.items ?? [])];
  if (!items.length) return null;
  return (
    <>
      <Heading>{t('arrivals.title')}</Heading>
      {items.map((a) => <ArrivalCard key={a.id} item={a} />)}
    </>
  );
}
