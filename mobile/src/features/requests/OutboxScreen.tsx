import { ScrollView, View } from 'react-native';
import { useI18n } from '@/lib/i18n';
import { useOutbox } from '@/lib/outbox-provider';
import type { OutboxItem } from '@/lib/outbox';
import { Banner, Button, Card, Heading, Muted, useTheme } from '@/ui';

function Row({ item, onRetry, onDiscard }: { item: OutboxItem; onRetry: () => void; onDiscard: () => void }) {
  const { t } = useI18n();
  const photos = Array.isArray(item.payload['photos']) ? (item.payload['photos'] as unknown[]).length : 0;
  return (
    <Card label={t(`outbox.kind.${item.kind.replace('.', '_')}`)} testID={`outbox-${item.id}`}>
      <Heading>{t(`outbox.kind.${item.kind.replace('.', '_')}`)}</Heading>
      <Muted>{t(`outbox.status.${item.status}`)}</Muted>
      {photos ? <Muted>{t('outbox.photos', { n: photos })}</Muted> : null}
      {item.attempts ? <Muted>{t('outbox.attempts', { n: item.attempts })}</Muted> : null}
      {item.status === 'failed' ? <Banner kind="error">{t('outbox.failedHint')}</Banner> : null}
      <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
        {item.status !== 'sending' ? <Button title={t('outbox.retry')} variant="secondary" onPress={onRetry} testID={`retry-${item.id}`} /> : null}
        <Button title={t('outbox.discard')} variant="ghost" onPress={onDiscard} testID={`discard-${item.id}`} />
      </View>
    </Card>
  );
}

/** Everything saved on this phone that has not reached Rekebo yet. */
export function OutboxScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const box = useOutbox();
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12 }}>
      {box.items.length === 0 ? <Muted>{t('outbox.empty')}</Muted> : null}
      {box.items.map((i) => (
        <Row key={i.id} item={i} onRetry={() => void box.retry(i.id)} onDiscard={() => void box.discard(i.id)} />
      ))}
    </ScrollView>
  );
}
