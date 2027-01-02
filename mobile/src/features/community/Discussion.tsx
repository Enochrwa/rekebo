import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Linking, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { apiBaseUrl, webBaseUrl } from '@/lib/api';
import { Banner, Button, Card, Chip, ErrorBanner, Heading, Muted, TextField, useTheme } from '@/ui';

export type Subject = 'post' | 'arrival' | 'story';
const REASONS = ['spam', 'scam', 'offensive', 'not_true', 'personal_data', 'other'] as const;
const idem = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;

function Report({ kind, id, title }: { kind: 'question' | 'answer'; id: string; title: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const send = useMutation({ mutationFn: (reason: (typeof REASONS)[number]) => call(auth.client.POST('/v1/community/reports', { body: { target_kind: kind, target_id: id, reason } })) });
  if (send.isSuccess) return <Banner kind="success">{t('community.reportSent')}</Banner>;
  if (!open) return <Button title={title} variant="ghost" onPress={() => setOpen(true)} testID={`report-${kind}-${id}`} />;
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {REASONS.map((r) => <Chip key={r} label={t(`community.reasons.${r}`)} onPress={() => send.mutate(r)} testID={`reason-${r}`} />)}
      {send.error ? <ErrorBanner error={send.error} /> : null}
    </View>
  );
}

/** Helpful, save, share and public questions under one post, arrival or story. */
export function Discussion({ kind, id, title }: { kind: Subject; id: string; title: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [body, setBody] = useState('');
  const path = { subject_kind: kind, subject_id: id };
  const data = useQuery({ queryKey: ['community', kind, id], retry: false, queryFn: () => call(auth.client.GET('/v1/public/community/{subject_kind}/{subject_id}', { params: { path } })) });
  const refresh = () => qc.invalidateQueries({ queryKey: ['community', kind, id] });
  const mark = useMutation({
    mutationFn: (v: { mark: 'saved' | 'helpful'; on: boolean }) => {
      const params = { path: { ...path, kind: v.mark } };
      return call(v.on ? auth.client.PUT('/v1/me/marks/{kind}/{subject_kind}/{subject_id}', { params }) : auth.client.DELETE('/v1/me/marks/{kind}/{subject_kind}/{subject_id}', { params }));
    },
    onSuccess: refresh,
  });
  const ask = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/community/{subject_kind}/{subject_id}/questions', { params: { path, header: { 'Idempotency-Key': idem() } }, body: { body } })),
    onSuccess: () => { setBody(''); return refresh(); },
  });
  const act = useMutation({
    mutationFn: (v: { question: string; what: 'block' | 'delete' }) => {
      const params = { path: { question_id: v.question } };
      return call(v.what === 'block' ? auth.client.POST('/v1/me/blocks/{question_id}', { params }) : auth.client.DELETE('/v1/me/questions/{question_id}', { params }));
    },
    onSuccess: refresh,
  });
  const c = data.data;
  if (!c) return null; // switched off, or nothing to discuss
  const error = ask.error ?? mark.error ?? act.error;
  const page = kind === 'post' ? '' : `${webBaseUrl()}/${kind === 'arrival' ? 'arrivals' : 'stories'}/${id}`;
  const card = `${apiBaseUrl()}/v1/public/share-cards/${kind}/${id}?lang=${locale}`;
  return (
    <View style={{ gap: 10 }}>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Chip label={t('community.helpful', { count: c.helpful })} selected={c.helpful_by_me} onPress={() => mark.mutate({ mark: 'helpful', on: !c.helpful_by_me })} testID="mark-helpful" />
        {kind === 'arrival' ? null : <Chip label={t(c.saved_by_me ? 'community.saved' : 'community.save')} selected={c.saved_by_me} onPress={() => mark.mutate({ mark: 'saved', on: !c.saved_by_me })} testID="mark-saved" />}
      </View>
      <Button title={t('community.shareWhatsapp')} variant="secondary" onPress={() => void Share.share({ message: `${title}\n${page || card}` })} testID="share" />
      <Button title={t('community.shareCard')} variant="ghost" onPress={() => void Linking.openURL(card)} testID="share-card" />
      <Heading>{t('community.questions')}</Heading>
      <Muted>{t('community.questionsHint')}</Muted>
      {c.questions.length === 0 ? <Muted>{t('community.noQuestions')}</Muted> : null}
      {c.questions.map((q) => (
        <Card key={q.id} testID={`question-${q.id}`}>
          <Text style={{ color: th.text, fontWeight: '600' }}>{q.body}</Text>
          {q.answer ? (
            <>
              <Muted>{t('community.shopAnswer')}</Muted>
              <Text style={{ color: th.text }}>{q.answer.body}</Text>
              {q.mine ? null : <Report kind="answer" id={q.id} title={t('community.reportAnswer')} />}
            </>
          ) : <Muted>{t('community.waiting')}</Muted>}
          {q.mine ? (
            <Button title={t('community.delete')} variant="ghost" onPress={() => act.mutate({ question: q.id, what: 'delete' })} />
          ) : (
            <>
              <Report kind="question" id={q.id} title={t('community.report')} />
              <Button title={t('community.block')} variant="ghost" onPress={() => act.mutate({ question: q.id, what: 'block' })} testID={`block-${q.id}`} />
            </>
          )}
        </Card>
      ))}
      {error ? <ErrorBanner error={error} /> : null}
      <TextField label={t('community.ask')} value={body} onChangeText={setBody} multiline maxLength={400} testID="ask-field" />
      <Button title={t('community.send')} loading={ask.isPending} disabled={body.trim().length < 3} onPress={() => ask.mutate()} testID="ask-send" />
    </View>
  );
}
