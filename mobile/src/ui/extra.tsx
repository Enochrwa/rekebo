import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { radius, space, truthLabel } from '@rekebo/design-tokens';
import { friendlyErrors, isConflict } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import type { Freshness } from '@/lib/search';
import { Banner, Button } from './controls';
import { Hills } from './brand';
import { headingFont, mendedCard, useTheme } from './theme';

/** Selectable pill (filters, type/status switches). 48dp tall for gloves-and-sunlight use. */
export function Chip({ label, selected, onPress, testID }: { label: string; selected?: boolean; onPress: () => void; testID?: string }) {
  const th = useTheme();
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected: !!selected }}
      accessibilityLabel={label}
      onPress={onPress}
      testID={testID}
      style={[styles.chip, { minHeight: th.touchTarget, borderColor: selected ? th.fill : th.border, backgroundColor: selected ? th.fill : th.card }]}
    >
      <Text style={{ color: selected ? th.onPrimary : th.text, fontWeight: selected ? '700' : '600' }}>{label}</Text>
    </Pressable>
  );
}

/** `verified` draws the gold corner. Pass it only for shops Rekebo has verified. */
export function Card({ children, onPress, label, testID, verified }: { children: ReactNode; onPress?: () => void; label?: string; testID?: string; verified?: boolean }) {
  const th = useTheme();
  const style = [styles.card, { backgroundColor: th.card, borderColor: th.border }, mendedCard, verified ? { overflow: 'hidden' as const } : null];
  const corner = verified ? <View style={[styles.corner, { borderBottomColor: th.gold }]} /> : null;
  if (!onPress) return <View style={style} testID={testID}>{children}{corner}</View>;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={style} testID={testID}>
      {children}
      {corner}
    </Pressable>
  );
}

/** Verification badge. Awarded by a person after checks — never purchasable, and the label never implies otherwise. */
export function TierBadge({ tier }: { tier: string }) {
  const { t } = useI18n();
  const th = useTheme();
  const key = tier === 'basic' || tier === 'verified' || tier === 'trusted' ? tier : 'none';
  const c = { none: { fg: th.textMuted, bg: th.muted }, basic: truthLabel.reported, verified: truthLabel.inspected, trusted: truthLabel.measured }[key];
  const label = t(`mobile.tier.${key}`);
  return (
    <View accessibilityLabel={label} style={[styles.pill, { backgroundColor: c.bg }]}>
      <Text style={{ color: c.fg, fontSize: 13, fontWeight: '700' }}>{label}</Text>
    </View>
  );
}

const FRESH_STYLE: Record<Freshness, { fg: string; bg: string }> = {
  fresh: truthLabel.inspected,
  ok: truthLabel.reported,
  stale: truthLabel.estimated,
};

export function FreshnessChip({ level, ago }: { level: Freshness; ago?: string | null }) {
  const { t } = useI18n();
  const c = FRESH_STYLE[level];
  const text = ago ? `${t(`mobile.freshness.${level}`)} · ${ago}` : t(`mobile.freshness.${level}`);
  return (
    <View accessibilityLabel={text} style={[styles.pill, { backgroundColor: c.bg }]}>
      <Text style={{ color: c.fg, fontSize: 12, fontWeight: '600' }}>{text}</Text>
    </View>
  );
}

export function Heading({ children }: { children: ReactNode }) {
  const th = useTheme();
  return <Text accessibilityRole="header" style={{ fontSize: 22, lineHeight: 28, fontFamily: headingFont, color: th.text }}>{children}</Text>;
}

export function Muted({ children }: { children: ReactNode }) {
  const th = useTheme();
  return <Text style={{ color: th.textMuted, fontSize: 14 }}>{children}</Text>;
}

/** Friendly, translated error(s) for any thrown value. Several field problems show as several lines. */
export function ErrorBanner({ error, onReload, onKeep }: { error: unknown; onReload?: () => void; onKeep?: () => void }) {
  const { t } = useI18n();
  // Someone else (another phone, a teammate) changed it first: say so, and offer a way forward.
  if (isConflict(error) && (onReload || onKeep)) {
    return (
      <View style={{ gap: 8 }} testID="conflict">
        <Banner kind="error">{t(onKeep ? 'conflict.bodyKeep' : 'conflict.body')}</Banner>
        {onKeep ? <Button title={t('conflict.keep')} onPress={onKeep} testID="conflict-keep" /> : null}
        {onReload ? <Button title={t('conflict.reload')} variant="secondary" onPress={onReload} testID="conflict-reload" /> : null}
      </View>
    );
  }
  const refs = friendlyErrors(error);
  return <Banner kind="error">{refs.map((r) => t(r.key, r.values)).join('\n')}</Banner>;
}

export function Loading() {
  const th = useTheme();
  return <View style={{ padding: space[6], alignItems: 'center' }}><ActivityIndicator color={th.primary} accessibilityLabel="loading" /></View>;
}

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: { title: string; onPress: () => void } }) {
  const th = useTheme();
  return (
    <View style={[styles.card, mendedCard, { alignItems: 'center', gap: space[3], backgroundColor: th.card, borderColor: th.border }]}>
      <View style={{ alignSelf: 'stretch', borderRadius: 14, overflow: 'hidden', backgroundColor: th.muted }}><Hills seed={title} height={88} /></View>
      <Text style={{ color: th.text, fontSize: 20, fontFamily: headingFont, textAlign: 'center' }}>{title}</Text>
      {body ? <Text style={{ color: th.textMuted, textAlign: 'center' }}>{body}</Text> : null}
      {action ? <Button title={action.title} variant="secondary" onPress={action.onPress} /> : null}
    </View>
  );
}

/** Failed load with a clear retry. `hasCache` = we are still showing the last good data above/below. */
export function RetryBlock({ error, onRetry, hasCache }: { error: unknown; onRetry: () => void; hasCache?: boolean }) {
  const { t } = useI18n();
  return (
    <View style={{ gap: space[2], padding: space[3] }}>
      <ErrorBanner error={error} />
      {hasCache ? <Muted>{t('mobile.common.showingSaved')}</Muted> : null}
      <Button title={t('common.retry')} variant="secondary" onPress={onRetry} testID="retry" />
    </View>
  );
}

const styles = StyleSheet.create({
  corner: { position: 'absolute', right: 0, bottom: 0, width: 0, height: 0, borderLeftWidth: 20, borderBottomWidth: 20, borderLeftColor: 'transparent' },
  chip: { borderWidth: 1, borderRadius: radius.full, paddingHorizontal: space[4], alignItems: 'center', justifyContent: 'center' },
  card: { borderWidth: 1, padding: 18, gap: space[2] },
  pill: { alignSelf: 'flex-start', borderRadius: radius.full, paddingHorizontal: space[2], paddingVertical: space[1] },
});

/** A count the shop can act on. Filled when there is work, outlined in red when it is late. */
export function StatTile({ label, value, late, onPress }: { label: string; value: number; late?: boolean; onPress: () => void }) {
  const th = useTheme();
  const busy = value > 0 && !late;
  const alarm = value > 0 && late;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`${value} ${label}`} onPress={onPress}
      style={{ flexBasis: '47%', flexGrow: 1, minHeight: 104, justifyContent: 'space-between', gap: 6, padding: 14, borderRadius: 18, borderBottomRightRadius: 4, borderWidth: alarm ? 2 : 1, borderColor: alarm ? th.danger : busy ? th.fill : th.border, backgroundColor: busy ? th.fill : th.card }}>
      <Text style={{ fontSize: 34, fontWeight: '700', color: busy ? th.onPrimary : th.text }}>{value}</Text>
      <Text style={{ color: busy ? th.onPrimary : th.text }}>{label}</Text>
    </Pressable>
  );
}
