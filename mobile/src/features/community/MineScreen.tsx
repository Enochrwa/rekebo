import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { ScrollView, Text } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, ErrorBanner, Heading, Muted, useTheme } from '@/ui';
import { Pair } from './Pair';

const href = (kind: string, id: string, slug?: string) => (kind === 'arrival' ? `/arrivals/${id}` : kind === 'story' ? `/stories/${id}` : slug ? `/s/${slug}` : '/feed');

/** Consent first: nothing about a repair is public until the customer says yes here. */
export function MineScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const lang = locale as Lang;
  const refresh = () => qc.invalidateQueries({ queryKey: ['me', 'community'] });
  const stories = useQuery({ queryKey: ['me', 'community', 'stories', lang], queryFn: () => call(auth.client.GET('/v1/me/stories', { params: { query: { lang } } })) });
  const saved = useQuery({ queryKey: ['me', 'community', 'saved'], queryFn: () => call(auth.client.GET('/v1/me/saved', { params: { query: { lang } } })) });
  const questions = useQuery({ queryKey: ['me', 'community', 'questions'], queryFn: () => call(auth.client.GET('/v1/me/questions', {})) });
  const blocks = useQuery({ queryKey: ['me', 'community', 'blocks'], queryFn: () => call(auth.client.GET('/v1/me/blocks')) });
  const consent = useMutation({
    mutationFn: (v: { id: string; approve: boolean; version: string; hash: string }) => call(auth.client.POST('/v1/me/stories/{story_id}/consent', { params: { path: { story_id: v.id } }, body: { approve: v.approve, version: v.version, content_hash: v.hash, lang } })),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (v: { what: 'story' | 'question' | 'block'; id: string }) => call(
      v.what === 'story' ? auth.client.DELETE('/v1/me/stories/{story_id}/consent', { params: { path: { story_id: v.id } } })
        : v.what === 'question' ? auth.client.DELETE('/v1/me/questions/{question_id}', { params: { path: { question_id: v.id } } })
          : auth.client.DELETE('/v1/me/blocks/{block_id}', { params: { path: { block_id: v.id } } }),
    ),
    onSuccess: refresh,
  });
  const error = stories.error ?? consent.error ?? remove.error;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 48 }}>
      <Heading>{t('community.consentTitle')}</Heading>
      {error ? <ErrorBanner error={error} /> : null}
      {stories.data?.items.length === 0 ? <Muted>{t('community.consentEmpty')}</Muted> : null}
      {stories.data?.items.map((s) => (
        <Card key={s.id} testID={`consent-${s.id}`}>
          <Muted>{`${s.shop_name}: ${t(`community.status.${s.status}`)}`}</Muted>
          {s.before && s.after ? <Pair before={s.before} after={s.after} /> : null}
          <Text style={{ color: th.text, fontWeight: '600' }}>{s.title}</Text>
          {s.body ? <Text style={{ color: th.text }}>{s.body}</Text> : null}
          {s.status === 'awaiting_consent' ? (
            <>
              <Muted>{s.consent_text}</Muted>
              <Button title={t('community.agree')} loading={consent.isPending} onPress={() => consent.mutate({ id: s.id, approve: true, version: s.consent_version, hash: s.content_hash })} testID="consent-agree" />
              <Button title={t('community.decline')} variant="secondary" onPress={() => consent.mutate({ id: s.id, approve: false, version: s.consent_version, hash: s.content_hash })} testID="consent-decline" />
            </>
          ) : null}
          {s.status === 'published' || s.status === 'hidden' ? <Button title={t('community.withdraw')} variant="secondary" onPress={() => remove.mutate({ what: 'story', id: s.id })} testID="consent-withdraw" /> : null}
        </Card>
      ))}
      <Button title={t('community.all')} variant="ghost" onPress={() => push(router, '/stories')} testID="open-stories" />
      <Heading>{t('community.savedTitle')}</Heading>
      {saved.data?.items.length === 0 ? <Muted>{t('community.savedEmpty')}</Muted> : null}
      {saved.data?.items.map((s) => <Button key={s.subject_id} title={`${s.title} (${s.shop_name})`} variant="ghost" onPress={() => push(router, href(s.subject_kind, s.subject_id, s.shop_slug))} />)}
      <Heading>{t('community.myQuestions')}</Heading>
      {questions.data?.items.map((q) => (
        <Card key={q.id}>
          <Muted>{q.subject_title}</Muted>
          <Text style={{ color: th.text, fontWeight: '600' }}>{q.body}</Text>
          <Text style={{ color: th.text }}>{q.answer?.body ?? t('community.waiting')}</Text>
          <Button title={t('community.delete')} variant="ghost" onPress={() => remove.mutate({ what: 'question', id: q.id })} />
        </Card>
      ))}
      {blocks.data?.items.length ? <Heading>{t('community.blocked')}</Heading> : null}
      {blocks.data?.items.map((b) => <Button key={b.id} title={`${t('community.unblock')}: ${b.note}`} variant="secondary" onPress={() => remove.mutate({ what: 'block', id: b.id })} />)}
    </ScrollView>
  );
}
