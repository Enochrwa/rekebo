import { Text, View } from 'react-native';
import { useI18n } from '@/lib/i18n';
import { Banner, Muted, TruthLabel, useTheme, mendedCard } from '@/ui';
import { dayLabel, detailLines, type PassportEvent, type T } from './model';

/** The history, newest first, each entry with its honesty label. */
export function Timeline({ events }: { events: readonly PassportEvent[] }) {
  const { t } = useI18n();
  const th = useTheme();
  const tt = t as unknown as T;
  if (events.length === 0) return <Muted>{t('passport.detail.noHistory')}</Muted>;
  return (
    <View style={{ gap: 8 }} testID="passport-timeline">
      {events.map((e) => {
        const lines = detailLines(e, tt);
        const who = e.shop ? `${t('passport.by_shop', { shop: e.shop.name })}${e.shop.verified ? ` · ${t('passport.verifiedShop')}` : ''}` : t(`passport.by.${e.recorded_by}`);
        return (
          <View key={e.id} style={{ borderWidth: 1, borderColor: th.border, ...mendedCard, padding: 10, gap: 2, opacity: e.corrected ? 0.6 : 1 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{t(`passport.event.${e.type}`)}</Text>
            <TruthLabel kind={e.truth_label} label={t(`passport.truth.${e.truth_label}`)} />
            {e.corrected ? <Muted>{t('passport.corrected')}</Muted> : null}
            <Muted>{`${dayLabel(e.occurred_at)} · ${who}`}</Muted>
            {lines.length ? <Text style={{ color: th.text }}>{lines.join(' · ')}</Text> : null}
          </View>
        );
      })}
    </View>
  );
}

export function ChainBadge({ chain }: { chain: { verified: boolean; events: number } }) {
  const { t } = useI18n();
  return <Banner kind={chain.verified ? 'success' : 'error'}>{`${chain.verified ? t('passport.detail.chainOk') : t('passport.detail.chainBad')} (${t('passport.detail.chainCount', { n: chain.events })})`}</Banner>;
}
