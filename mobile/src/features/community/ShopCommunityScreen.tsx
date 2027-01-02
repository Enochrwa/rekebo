import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import type { components } from '@rekebo/api-client';
import { useAuthManager } from '@/auth/auth-provider';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, ErrorBanner, Heading, Muted, TextField, useTheme } from '@/ui';

type Candidate = components['schemas']['CandidateOut'];
type Thread = components['schemas']['ThreadOut'];

function NewStory({ businessId, candidate, onDone }: { businessId: string; candidate: Candidate; onDone: () => unknown }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [before, setBefore] = useState(candidate.photos[0]?.id ?? '');
  const [after, setAfter] = useState(candidate.photos.at(-1)?.id ?? '');
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  // One key per form, so a retry after a lost reply cannot ask the customer twice.
  const [key] = useState(() => `story-${candidate.ticket_id}-${Date.now().toString(36)}`);
  const send = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/stories', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': key } }, body: { ticket_id: candidate.ticket_id, before_photo_id: before, after_photo_id: after, title, body, lang: locale as Lang } })),
    onSuccess: onDone,
  });
  const chooser = (value: string, set: (id: string) => void, name: string, slot: string) => (
    <View style={{ gap: 4 }}>
      <Text style={{ color: th.text, fontWeight: '600' }}>{name}</Text>
      <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
        {candidate.photos.map((p) => (
          <Pressable key={p.id} accessibilityRole="radio" accessibilityState={{ selected: value === p.id }} accessibilityLabel={`${name}: ${p.stage}`} onPress={() => set(p.id)} testID={`${slot}-${p.id}`} style={{ borderWidth: 4, borderColor: value === p.id ? th.thread : 'transparent' }}>
            <Image source={{ uri: p.photo.url }} style={{ width: 88, height: 88 }} />
          </Pressable>
        ))}
      </ScrollView>
    </View>
  );
  return (
    <Card testID={`candidate-${candidate.ticket_id}`}>
      <Text style={{ color: th.text, fontWeight: '600' }}>{`${t('community.repair')} ${candidate.code}, ${candidate.category_name}`}</Text>
      {chooser(before, setBefore, t('community.before'), 'before')}
      {chooser(after, setAfter, t('community.after'), 'after')}
      <TextField label={t('community.titleField')} value={title} onChangeText={setTitle} maxLength={100} testID="story-title" />
      <TextField label={t('community.bodyField')} value={body} onChangeText={setBody} maxLength={600} multiline testID="story-body" />
      {send.error ? <ErrorBanner error={send.error} /> : null}
      <Button title={t('community.askCustomer')} loading={send.isPending} disabled={title.trim().length < 3 || before === after} onPress={() => send.mutate()} testID="story-send" />
    </Card>
  );
}

function Question({ businessId, thread, manage, onDone }: { businessId: string; thread: Thread; manage: boolean; onDone: () => unknown }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [body, setBody] = useState(thread.answer?.body ?? '');
  const act = useMutation({
    mutationFn: (what: 'answer' | 'block') => {
      const path = { business_id: businessId, question_id: thread.id };
      return call(what === 'answer'
        ? auth.client.PUT('/v1/businesses/{business_id}/questions/{question_id}/answer', { params: { path }, body: { body } })
        : auth.client.POST('/v1/businesses/{business_id}/blocks/{question_id}', { params: { path } }));
    },
    onSuccess: onDone,
  });
  return (
    <Card testID={`thread-${thread.id}`}>
      <Muted>{thread.subject_title}</Muted>
      <Text style={{ color: th.text, fontWeight: '600' }}>{thread.body}</Text>
      {act.error ? <ErrorBanner error={act.error} /> : null}
      {manage ? (
        <>
          <TextField label={t('community.answer')} value={body} onChangeText={setBody} maxLength={600} multiline testID={`answer-${thread.id}`} />
          <Button title={t('community.publishAnswer')} disabled={body.trim().length < 2} loading={act.isPending} onPress={() => act.mutate('answer')} testID={`publish-${thread.id}`} />
          <Button title={t('community.blockAsker')} variant="ghost" onPress={() => act.mutate('block')} />
        </>
      ) : <Text style={{ color: th.text }}>{thread.answer?.body ?? t('community.waiting')}</Text>}
    </Card>
  );
}

/** Answer questions and share repairs. The server refuses what a technician may not do; the
 *  manager-only lists simply do not load for them. */
export function ShopCommunityScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const lang = locale as Lang;
  const path = { business_id: businessId };
  const key = ['shop', businessId, 'community'];
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const summary = useQuery({ queryKey: [...key, 'summary'], retry: false, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/community-summary', { params: { path } })) });
  const questions = useQuery({ queryKey: [...key, 'questions'], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/questions', { params: { path } })) });
  const stories = useQuery({ queryKey: [...key, 'stories', lang], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/stories', { params: { path, query: { lang } } })) });
  const candidates = useQuery({ queryKey: [...key, 'candidates', lang], retry: false, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/story-candidates', { params: { path, query: { lang } } })) });
  const blocks = useQuery({ queryKey: [...key, 'blocks'], retry: false, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/blocks', { params: { path } })) });
  const remove = useMutation({
    mutationFn: (v: { what: 'story' | 'block'; id: string }) => call(v.what === 'story'
      ? auth.client.DELETE('/v1/businesses/{business_id}/stories/{story_id}', { params: { path: { ...path, story_id: v.id } } })
      : auth.client.DELETE('/v1/businesses/{business_id}/blocks/{block_id}', { params: { path: { ...path, block_id: v.id } } })),
    onSuccess: refresh,
  });
  const manage = candidates.isSuccess;
  const error = questions.error ?? stories.error ?? remove.error;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      {error ? <ErrorBanner error={error} /> : null}
      {summary.data ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
          {([
            ['pulseQuestions', summary.data.unanswered, true],
            ['pulseConsent', summary.data.awaiting_consent, false],
            ['pulseStories', summary.data.published_stories, false],
            ['pulseViews', summary.data.story_views, false],
            ['pulseHelpful', summary.data.helpful, false],
          ] as const).map(([name, n, mine]) => {
            const waiting = mine && n > 0;
            const colour = waiting ? th.onPrimary : th.text;
            return (
              <View key={name} accessible testID={name} style={{ flexGrow: 1, flexBasis: '45%', padding: 6, borderRadius: 18, borderBottomRightRadius: 4, backgroundColor: waiting ? th.fill : th.card }}>
                <View style={{ padding: 8, gap: 2, borderWidth: 2, borderStyle: 'dashed', borderColor: waiting ? th.thread : th.border, borderRadius: 13, borderBottomRightRadius: 3 }}>
                  <Text style={{ color: colour, fontSize: 28, fontWeight: '700' }}>{n}</Text>
                  <Text style={{ color: colour, fontSize: 13 }}>{t(`community.${name}`)}</Text>
                </View>
              </View>
            );
          })}
        </View>
      ) : null}
      <Heading>{t('community.toAnswer')}</Heading>
      {questions.data?.items.length === 0 ? <Muted>{t('community.noQuestions')}</Muted> : null}
      {questions.data?.items.map((q) => <Question key={q.id} businessId={businessId} thread={q} manage={manage} onDone={refresh} />)}
      {manage ? (
        <>
          <Heading>{t('community.newStory')}</Heading>
          <Muted>{t('community.newStoryHint')}</Muted>
          {candidates.data.can_publish ? null : <Muted>{t('community.needVerified')}</Muted>}
          {candidates.data.items.length === 0 ? <Muted>{t('community.noCandidates')}</Muted> : null}
          {candidates.data.can_publish ? candidates.data.items.map((c) => <NewStory key={c.ticket_id} businessId={businessId} candidate={c} onDone={refresh} />) : null}
        </>
      ) : null}
      <Heading>{t('community.shopStories')}</Heading>
      {stories.data?.items.map((s) => (
        <Card key={s.id}>
          <Text style={{ color: th.text, fontWeight: '600' }}>{s.title}</Text>
          <Muted>{`${t(`community.status.${s.status}`)}. ${t('community.views', { count: s.views })}. ${t('community.helpful', { count: s.helpful })}`}</Muted>
          {manage ? <Button title={t('community.delete')} variant="ghost" onPress={() => remove.mutate({ what: 'story', id: s.id })} /> : null}
        </Card>
      ))}
      {blocks.data?.items.map((b) => <Button key={b.id} title={`${t('community.unblock')}: ${b.note}`} variant="secondary" onPress={() => remove.mutate({ what: 'block', id: b.id })} />)}
    </ScrollView>
  );
}
