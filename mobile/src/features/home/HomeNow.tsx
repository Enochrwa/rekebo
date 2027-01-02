import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import { useQuery } from '@tanstack/react-query';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, type ComponentProps } from 'react';
import { Pressable, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, Heading, headingFont, mendedCard, Muted, Seam, useTheme } from '@/ui';

type IconName = ComponentProps<typeof MaterialCommunityIcons>['name'];
const SHORTCUTS: { href: string; key: string; icon: IconName }[] = [
  { href: '/devices', key: 'nav.devices', icon: 'cellphone' },
  { href: '/requests', key: 'nav.requests', icon: 'clipboard-text-outline' },
  { href: '/market', key: 'nav.market', icon: 'shopping-outline' },
  { href: '/repairs', key: 'repairs.mine', icon: 'wrench-outline' },
];

/** What needs the customer right now: one repair and one request, each with its next action. */
export function HomeNow() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const q = useQuery({
    queryKey: ['me', 'home', locale],
    queryFn: () => call(auth.client.GET('/v1/me/home', { params: { query: { lang: locale } } })),
    refetchInterval: 60_000,
  });
  const { refetch } = q;
  useFocusEffect(useCallback(() => void refetch(), [refetch]));
  const repair = q.data?.repair ?? null;
  const request = q.data?.request ?? null;
  const ready = repair?.status === 'ready';
  // A failed load stays quiet: the rest of Home works without the summary, and it retries by itself.
  return (
    <View style={{ gap: 12 }}>
      {repair || request ? <Heading>{t('homePage.attention')}</Heading> : null}
      {repair ? (
        <Card testID="home-repair">
          <Text style={{ fontFamily: headingFont, fontSize: 20, color: th.text }}>{repair.item}</Text>
          <Muted>{repair.shop.name}</Muted>
          <Seam done={repair.step} total={repair.steps} />
          <Text style={{ color: th.text, fontSize: 16, fontWeight: '700' }}>{ready ? t('homePage.collect', { shop: repair.shop.name }) : t(`repairs.status.${repair.status}`)}</Text>
          <Muted>
            {t('homePage.step', { step: repair.step, total: repair.steps })}
            {ready ? '' : `. ${t('homePage.readyBy', { date: new Date(repair.promised_ready_at).toLocaleDateString(locale, { day: 'numeric', month: 'long' }) })}`}
          </Muted>
          {repair.overdue ? <Text style={{ color: th.danger, fontWeight: '700' }}>{t('homePage.late')}</Text> : null}
          <Button title={t('homePage.follow')} onPress={() => push(router, `/requests/${repair.request_id}`)} testID="home-follow" />
          {(q.data?.repairs_active ?? 0) > 1 ? <Button variant="ghost" title={t('homePage.moreRepairs', { count: q.data!.repairs_active })} onPress={() => push(router, '/repairs')} /> : null}
        </Card>
      ) : null}
      {request ? (
        <Card testID="home-request">
          <Text style={{ fontFamily: headingFont, fontSize: 20, color: th.text }}>{request.item}</Text>
          {request.quote_count === 0 ? <Muted>{t('homePage.waiting')}</Muted> : null}
          <Button
            title={request.quote_count > 0 ? t('homePage.compareCount', { count: request.quote_count }) : t('homePage.open')}
            variant={request.quote_count > 0 && !repair ? 'primary' : 'secondary'}
            onPress={() => push(router, `/requests/${request.request_id}`)}
            testID="home-open-request"
          />
          {(q.data?.requests_waiting ?? 0) > 1 ? <Button variant="ghost" title={t('homePage.moreRequests', { count: q.data!.requests_waiting })} onPress={() => push(router, '/requests')} /> : null}
        </Card>
      ) : null}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
        {SHORTCUTS.map((s) => (
          <Pressable
            key={s.href}
            accessibilityRole="button"
            accessibilityLabel={t(s.key)}
            onPress={() => push(router, s.href)}
            style={[mendedCard, { flexGrow: 1, flexBasis: '45%', minHeight: 96, padding: 16, gap: 10, justifyContent: 'space-between', borderWidth: 1, borderColor: th.border, backgroundColor: th.card }]}
          >
            <MaterialCommunityIcons name={s.icon} size={28} color={th.primary} />
            <Text style={{ color: th.text, fontSize: 16, fontWeight: '600' }}>{t(s.key)}</Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}
