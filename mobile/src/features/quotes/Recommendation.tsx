import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Card, Chip, Muted, useTheme } from '@/ui';

const PRIORITIES = ['balanced', 'price', 'quality', 'speed', 'nearby'] as const;

/** The six-factor suggestion, always with its reasons and weights. No score is shown. */
export function Recommendation({ requestId, shops }: { requestId: string; shops: Record<string, string> }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const [priority, setPriority] = useState<(typeof PRIORITIES)[number]>('balanced');
  const found = useQuery({
    queryKey: ['quotes', requestId, 'recommendation', priority, Object.keys(shops).join(',')],
    queryFn: () => call(auth.client.GET('/v1/me/requests/{request_id}/recommendation', { params: { path: { request_id: requestId }, query: { priority } } })),
  });
  const data = found.data;
  const top = data?.picks?.[0];
  const names = (fs: string[]) => fs.map((f) => tt(`recommend.factor.${f}`)).join(', ');
  return (
    <Card testID="recommendation">
      <View style={{ gap: 8 }}>
        <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{t('recommend.title')}</Text>
        <Muted>{t('recommend.intro')}</Muted>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {PRIORITIES.map((p) => <Chip key={p} label={tt(`recommend.priority.${p}`)} selected={p === priority} onPress={() => setPriority(p)} testID={`priority-${p}`} />)}
        </View>
        {data?.available && top ? (
          <View style={{ gap: 4 }}>
            <Text style={{ color: th.text, fontSize: 16, fontWeight: '700' }}>{tt('recommend.first', { shop: shops[top.quote_id] ?? '' })}</Text>
            {top.strengths.length ? <Text style={{ color: th.text }}>{tt('recommend.best', { factors: names(top.strengths) })}</Text> : null}
            {top.tradeoffs.length ? <Text style={{ color: th.text }}>{tt('recommend.weaker', { factors: names(top.tradeoffs) })}</Text> : null}
            {data.close_call ? <Text style={{ color: th.text }}>{t('recommend.closeCall')}</Text> : null}
            <Muted>{Object.entries(data.weights ?? {}).map(([f, percent]) => tt('recommend.weight', { factor: tt(`recommend.factor.${f}`), percent })).join(' · ')}</Muted>
            <Muted>{t('recommend.estimate')}</Muted>
          </View>
        ) : null}
      </View>
    </Card>
  );
}
