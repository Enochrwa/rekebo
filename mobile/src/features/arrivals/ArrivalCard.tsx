import { useRouter } from 'expo-router';
import { useEffect, useState, type ReactNode } from 'react';
import { Text } from 'react-native';
import { money } from '@/features/quotes/model';
import { Photos } from '@/features/social/FeedScreen';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, Muted, useTheme } from '@/ui';
import { timeLeft, type Arrival } from './model';

export function Countdown({ releasedAt }: { releasedAt: string }) {
  const { t } = useI18n();
  const th = useTheme();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, []);
  return <Text style={{ color: th.primary, fontWeight: '700' }}>{t('arrivals.dropsIn', timeLeft(releasedAt, now))}</Text>;
}

/** Name, price and stock; `open` adds the button to the item's own page. */
export function ArrivalCard({ item, open = true, children }: { item: Arrival; open?: boolean; children?: ReactNode }) {
  const { t } = useI18n();
  const th = useTheme();
  const router = useRouter();
  return (
    <Card testID={`arrival-${item.id}`} verified={item.shop.verification_tier === 'verified' || item.shop.verification_tier === 'trusted'}>
      <Photos photos={item.photos} />
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 17 }}>{item.title}</Text>
      <Muted>{`${item.shop.name} · ${item.category_name} · ${t(`arrivals.condition.${item.condition}`)}`}</Muted>
      <Text style={{ color: th.text, fontSize: 18, fontWeight: '700' }}>{money(item.price, item.currency)}</Text>
      {item.previous_price ? <Muted>{t('arrivals.was', { price: money(item.previous_price, item.currency) })}</Muted> : null}
      {item.availability === 'upcoming' ? (
        <Countdown releasedAt={item.released_at} />
      ) : (
        <Muted>{item.availability === 'sold_out' ? t('arrivals.soldOut') : t('arrivals.inStock', { count: item.quantity ?? 0 })}</Muted>
      )}
      {item.sizes.length ? <Muted>{t('arrivals.sizes', { sizes: item.sizes.join(', ') })}</Muted> : null}
      {open ? <Button title={item.title} variant="secondary" onPress={() => push(router, `/arrivals/${item.id}`)} testID={`open-arrival-${item.id}`} /> : null}
      {children}
    </Card>
  );
}
