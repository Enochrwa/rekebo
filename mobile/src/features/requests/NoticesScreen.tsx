import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text } from 'react-native';
import type { components } from '@rekebo/api-client';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, useTheme } from '@/ui';
import { noticePath } from './model';

type Prefs = components['schemas']['PreferencesOut'];
type Channel = 'whatsapp' | 'sms';

/** Notices carry ISO dates; show them the way the reader writes dates. */
const noticeDate = (value: unknown): string =>
  typeof value === 'string' && value ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value)) : '';

export function NoticesScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['notices'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/me/notifications', { params: { query: pageParam ? { cursor: pageParam } : {} } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const prefs = useQuery({ queryKey: ['notice-prefs'], queryFn: () => call(auth.client.GET('/v1/me/notification-preferences')) });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];

  async function open(id: string, kind: string, params: Record<string, unknown>, read: boolean) {
    push(router, noticePath(kind, params));
    if (!read) {
      await auth.client.POST('/v1/me/notifications/{notification_id}/read', { params: { path: { notification_id: id } } });
      await qc.invalidateQueries({ queryKey: ['notices'] });
    }
  }

  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <Muted>{t('notices.empty')}</Muted> : null}
      {items.map((n) => {
        const text = t(`notices.kinds.${n.kind.replace('.', '_')}${n.kind === 'message.new' ? (n.params['business_id'] ? '_shop' : '_customer') : ''}`, {
          code: String(n.params['code'] ?? ''), customers: String(n.params['customers'] ?? ''), item: String(n.params['item'] ?? ''), district: String(n.params['district'] ?? ''),
          count: Number(n.params['count'] ?? 0), shop: String(n.params['shop'] ?? ''), title: String(n.params['title'] ?? ''), amount: String(n.params['amount'] ?? ''),
          date: noticeDate(n.params['date']), target: Number(n.params['target'] ?? 0),
        });
        return (
          <Card key={n.id} label={text} onPress={() => void open(n.id, n.kind, n.params, n.read)} testID={`notice-${n.id}`}>
            {n.read ? null : <Muted>{t('notices.unread')}</Muted>}
            <Text style={{ color: th.text, fontWeight: n.read ? '400' : '700' }}>{text}</Text>
          </Card>
        );
      })}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      {prefs.data ? <Preferences initial={prefs.data} /> : null}
    </ScrollView>
  );
}

function Preferences({ initial }: { initial: Prefs }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const [value, setValue] = useState(initial);
  const save = useMutation({
    mutationFn: () => call(auth.client.PUT('/v1/me/notification-preferences', { body: { ...value, topics: undefined } as unknown as Prefs })),
  });
  const set = (patch: Partial<Prefs>) => { save.reset(); setValue((v) => ({ ...v, ...patch })); };
  const channel = (c: Channel, on: boolean) => {
    const others = (value.opted_in ?? []).filter((x) => x !== c);
    set({ opted_in: on ? [...others, c] : others });
  };
  return (
    <>
      <Heading>{t('notices.prefsTitle')}</Heading>
      <Muted>{t('notices.prefsIntro')}</Muted>
      {(['whatsapp', 'sms'] as const).map((c) => (
        <SwitchRow key={c} label={t(`notices.${c}`)} value={value.opted_in?.includes(c) ?? false} onValueChange={(on) => channel(c, on)} />
      ))}
      {value.topics.map((topic) => (
        <SwitchRow
          key={topic}
          label={t(`notices.topics.${topic}`)}
          value={!value.topics_off?.includes(topic)}
          onValueChange={(on) => {
            const others = (value.topics_off ?? []).filter((x) => x !== topic);
            set({ topics_off: on ? others : [...others, topic] });
          }}
        />
      ))}
      <Muted>{t('notices.quietHint')}</Muted>
      {save.isError ? <ErrorBanner error={save.error} /> : null}
      {save.isSuccess ? <Banner kind="success">{t('notices.saved')}</Banner> : null}
      <Button title={t('notices.save')} loading={save.isPending} onPress={() => save.mutate()} testID="save-prefs" />
    </>
  );
}
