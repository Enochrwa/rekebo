import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Chip, ErrorBanner, Heading, Loading, Muted, TextField, useTheme, mendedCard } from '@/ui';
import { callTagged, draftProblem, emptyQuote, fromShopQuote, GRADES, KINDS, lineTotal, MAX_LINES, money, newKey, newLine, quoteTotal, toBody, type LineDraft, type PartGrade, type QuoteDraft } from './model';

const digits = (v: string) => v.replace(/\D/g, '');

/** Lines, warranty, time and validity: shared by the quote builder and the walk-in form. */
export function QuoteFields({ value, onChange, suggestions }: { value: QuoteDraft; onChange: (v: QuoteDraft) => void; suggestions?: { catalog_item_id: string; kind: LineDraft['kind']; description: string; unit_amount?: number | null }[] }) {
  const { t } = useI18n();
  const th = useTheme();
  const setLine = (key: string, patch: Partial<LineDraft>) => onChange({ ...value, lines: value.lines.map((l) => (l.key === key ? { ...l, ...patch } : l)) });
  return (
    <View style={{ gap: 12 }}>
      {suggestions && suggestions.length > 0 ? (
        <View style={{ gap: 6 }}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{t('quotes.builder.suggestions')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {suggestions.map((s) => (
              <Chip key={s.catalog_item_id} label={`+ ${s.description}`} onPress={() => value.lines.length < MAX_LINES && onChange({ ...value, lines: [...value.lines.filter((l) => l.description || l.unit), { ...newLine(s.kind), description: s.description, unit: s.unit_amount != null ? String(s.unit_amount) : '', catalogItemId: s.catalog_item_id }] })} />
            ))}
          </View>
        </View>
      ) : null}
      {value.lines.map((l, i) => (
        <View key={l.key} style={{ gap: 8, borderWidth: 1, borderColor: th.border, ...mendedCard, padding: 12 }} testID={`line-${i}`}>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {KINDS.map((k) => <Chip key={k} label={t(`quotes.kinds.${k}`)} selected={l.kind === k} onPress={() => setLine(l.key, { kind: k, grade: k === 'part' ? l.grade : '' })} />)}
          </View>
          <TextField label={t('quotes.builder.description')} maxLength={120} value={l.description} onChangeText={(v) => setLine(l.key, { description: v })} />
          {l.kind === 'part' ? (
            <View style={{ gap: 6 }}>
              <Text style={{ color: th.text, fontWeight: '600' }}>{t('quotes.builder.grade')}</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {GRADES.map((g: PartGrade) => <Chip key={g} label={t(`quotes.grades.${g}`)} selected={l.grade === g} onPress={() => setLine(l.key, { grade: g })} />)}
              </View>
              <Muted>{t('quotes.gradeHint')}</Muted>
            </View>
          ) : null}
          <TextField label={t('quotes.builder.qty')} keyboardType="number-pad" value={l.quantity} onChangeText={(v) => setLine(l.key, { quantity: digits(v) })} />
          <TextField label={t('quotes.builder.unit')} keyboardType="number-pad" value={l.unit} onChangeText={(v) => setLine(l.key, { unit: digits(v) })} />
          <Text style={{ color: th.text }}>{`${t('quotes.builder.lineTotal')}: ${money(lineTotal(l))}`}</Text>
          {value.lines.length > 1 ? <Button title={t('quotes.builder.remove')} variant="secondary" onPress={() => onChange({ ...value, lines: value.lines.filter((x) => x.key !== l.key) })} /> : null}
        </View>
      ))}
      {value.lines.length < MAX_LINES ? <Button title={t('quotes.builder.addLine')} variant="secondary" onPress={() => onChange({ ...value, lines: [...value.lines, newLine('part')] })} /> : null}
      <TextField label={t('quotes.builder.warranty')} keyboardType="number-pad" value={value.warranty} onChangeText={(v) => onChange({ ...value, warranty: digits(v) })} />
      <TextField label={t('quotes.builder.turnaround')} keyboardType="number-pad" value={value.hours} onChangeText={(v) => onChange({ ...value, hours: digits(v) })} />
      <TextField label={t('quotes.builder.validDays')} keyboardType="number-pad" value={value.validDays} onChangeText={(v) => onChange({ ...value, validDays: digits(v) })} />
      <TextField label={t('quotes.builder.note')} multiline maxLength={400} value={value.note} onChangeText={(v) => onChange({ ...value, note: v })} />
      <View style={{ padding: 16, borderRadius: 18, borderBottomRightRadius: 4, backgroundColor: th.muted }}>
        <Text style={{ color: th.text, fontSize: 24, fontWeight: '800' }}>{`${t('quotes.total')}: ${money(quoteTotal(value))}`}</Text>
      </View>
    </View>
  );
}

export function QuoteBuilderScreen({ businessId, requestId }: { businessId: string; requestId: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const [draft, setDraft] = useState<QuoteDraft>(emptyQuote);
  const [quoteId, setQuoteId] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const etag = useRef('');
  const createKey = useRef(newKey());
  const sendKey = useRef(newKey());
  const base = { business_id: businessId };

  const request = useQuery({ queryKey: ['shop-request', businessId, requestId, locale], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/requests/{request_id}', { params: { path: { ...base, request_id: requestId }, query: { lang: locale } } })) });
  const suggestions = useQuery({ queryKey: ['quote-suggestions', businessId, requestId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/requests/{request_id}/quote-suggestions', { params: { path: { ...base, request_id: requestId } } })) });
  const existing = useQuery({ queryKey: ['shop-draft', businessId, requestId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/quotes', { params: { path: base, query: { request_id: requestId, status: 'draft', lang: locale } } })) });
  useEffect(() => {
    const first = existing.data?.items[0];
    if (!first || quoteId) return;
    void callTagged(auth.client.GET('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path: { ...base, quote_id: first.id }, query: { lang: locale } } })).then(({ data, etag: tag }) => {
      etag.current = tag;
      setQuoteId(data.id);
      setDraft(fromShopQuote(data));
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existing.data]);

  const save = useMutation({
    mutationFn: async () => {
      const body = toBody(draft);
      return quoteId
        ? callTagged(auth.client.PUT('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path: { ...base, quote_id: quoteId }, header: { 'If-Match': etag.current }, query: { lang: locale } }, body }))
        : callTagged(auth.client.POST('/v1/businesses/{business_id}/quotes', { params: { path: base, header: { 'Idempotency-Key': createKey.current }, query: { lang: locale } }, body: { ...body, request_id: requestId } }));
    },
    onSuccess: ({ data, etag: tag }) => { setQuoteId(data.id); etag.current = tag; setSaved(true); },
  });
  const send = useMutation({
    mutationFn: async () => {
      const { data, etag: tag } = await save.mutateAsync();
      return call(auth.client.POST('/v1/businesses/{business_id}/quotes/{quote_id}/send', { params: { path: { ...base, quote_id: data.id }, header: { 'Idempotency-Key': sendKey.current, 'If-Match': tag }, query: { lang: locale } } }));
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['shop-quotes', businessId] });
      await qc.invalidateQueries({ queryKey: ['shop-requests', businessId] });
      push(router, `/biz/${businessId}/quotes`);
    },
  });

  /** After a conflict: fetch the current version. `load` replaces the screen with it; otherwise the edits stay and only the version tag moves on. */
  async function takeLatest(load: boolean) {
    if (!quoteId) return;
    const { data, etag: tag } = await callTagged(auth.client.GET('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path: { ...base, quote_id: quoteId }, query: { lang: locale } } }));
    etag.current = tag;
    save.reset();
    send.reset();
    if (load) { setDraft(fromShopQuote(data)); setSaved(false); } else { save.mutate(); }
  }

  const problem = draftProblem(draft);
  const r = request.data;
  if (request.isLoading) return <Loading />;
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('quotes.builder.title', { item: r?.category_name ?? '…' })}</Heading>
      {r ? <Muted>{r.district_name}</Muted> : null}
      {r ? <Text>{r.description}</Text> : null}
      <QuoteFields value={draft} onChange={(v) => { setDraft(v); setSaved(false); }} suggestions={suggestions.data} />
      {problem ? <Muted>{t(`quotes.builder.${problem}`)}</Muted> : null}
      {saved ? <Banner kind="success">{t('quotes.builder.saved')}</Banner> : null}
      {save.isError || send.isError ? <ErrorBanner error={save.error ?? send.error} onKeep={() => void takeLatest(false)} onReload={() => void takeLatest(true)} /> : null}
      <Button title={t('quotes.builder.saveDraft')} variant="secondary" loading={save.isPending} disabled={problem !== null || send.isPending} onPress={() => save.mutate()} testID="save-draft" />
      {confirming ? (
        <Banner kind="info">
          <View style={{ gap: 8 }}>
            <Text>{t('quotes.builder.sendConfirm', { amount: money(quoteTotal(draft)) })}</Text>
            <Button title={t('quotes.builder.send')} loading={send.isPending} onPress={() => send.mutate()} testID="confirm-send" />
            <Button title={t('common.cancel')} variant="secondary" onPress={() => setConfirming(false)} />
          </View>
        </Banner>
      ) : <Button title={t('quotes.builder.send')} disabled={problem !== null} onPress={() => setConfirming(true)} testID="send-quote" />}
    </ScrollView>
  );
}
