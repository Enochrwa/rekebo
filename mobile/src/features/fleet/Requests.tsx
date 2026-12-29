import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { push } from '@/lib/nav';
import { Banner, Button, Card, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, TextField } from '@/ui';
import { canWrite, day, deviceName, Screen, useFleet, useIntentKey, type GroupRequest, type Organisation } from './common';

export function Requests({ org }: { org: Organisation }) {
  const { t, lang, auth, th } = useFleet();
  const router = useRouter();
  const [creating, setCreating] = useState(false);
  const list = useInfiniteQuery({
    queryKey: ['fleet', org.id, 'requests', lang],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/organizations/{organization_id}/requests', { params: { path: { organization_id: org.id }, query: { lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <View style={{ gap: 12 }}>
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <Muted>{t('fleet.requests.none')}</Muted> : null}
      {items.map((r) => (
        <Card key={r.id} label={r.title} testID={`request-${r.id}`} onPress={() => push(router, `/fleet/${org.id}/requests/${r.id}`)}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{r.title}</Text>
          <Muted>{`${t(`fleet.requests.status.${r.status}`)} · ${t('fleet.requests.devices', { count: r.lines.length })} · ${t('fleet.requests.quoteCount', { count: r.quotes.length })}`}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('fleet.devices.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      {canWrite(org) ? <Button title={t('fleet.requests.new')} variant="secondary" testID="new-request" onPress={() => setCreating((v) => !v)} /> : null}
      {creating ? <NewRequest org={org} /> : null}
    </View>
  );
}

export function NewRequest({ org }: { org: Organisation }) {
  const { t, lang, auth } = useFleet();
  const router = useRouter();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const [title, setTitle] = useState('');
  const [note, setNote] = useState('');
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [names, setNames] = useState<Record<string, string>>({});
  const [search, setSearch] = useState('');
  const devices = useQuery({
    queryKey: ['fleet', org.id, 'devices', 'choose', search, lang],
    queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}/devices', { params: { path: { organization_id: org.id }, query: { lang, status: 'active', limit: 100, ...(search.trim() ? { q: search.trim() } : {}) } } })),
  });
  const lines = Object.entries(picked).map(([device_id, problem]) => ({ device_id, problem }));
  const ready = title.trim().length >= 3 && lines.length > 0 && lines.every((l) => l.problem.trim().length >= 3);
  const send = useMutation({
    mutationFn: () => {
      const body = { title, note, lines };
      return call(auth.client.POST('/v1/organizations/{organization_id}/requests', { params: { path: { organization_id: org.id }, header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body }));
    },
    onSuccess: (made) => {
      keyFor.done(); setPicked({}); setNames({}); setTitle(''); setNote('');
      void qc.invalidateQueries({ queryKey: ['fleet', org.id] });
      push(router, `/fleet/${org.id}/requests/${made.id}`);
    },
  });
  const full = lines.length >= org.max_devices_per_request;
  const found = (devices.data?.items ?? []).filter((d) => !d.in_request).map((d) => ({ id: d.id, name: `${d.asset_tag ? `${d.asset_tag} · ` : ''}${deviceName(d)}` }));
  const choices = [...Object.keys(picked).filter((id) => !found.some((d) => d.id === id)).map((id) => ({ id, name: names[id] ?? '' })), ...found];
  const toggle = (id: string, on: boolean) => setPicked((now) => {
    const next = { ...now };
    if (on) next[id] = '';
    else delete next[id];
    return next;
  });
  return (
    <View style={{ gap: 12 }}>
      <Muted>{t('fleet.requests.privacy')}</Muted>
      {org.verified ? null : <Muted>{t('fleet.unverifiedHint', { devices: org.device_limit, lines: org.max_devices_per_request })}</Muted>}
      <TextField label={t('fleet.requests.title')} value={title} onChangeText={setTitle} maxLength={80} testID="request-title" />
      <TextField label={t('fleet.requests.note')} value={note} onChangeText={setNote} multiline maxLength={500} />
      <Muted>{t('fleet.requests.pick')}</Muted>
      {devices.error ? <ErrorBanner error={devices.error} /> : null}
      <TextField label={t('fleet.requests.search')} value={search} onChangeText={setSearch} maxLength={60} />
      {choices.map((d) => (
        <Card key={d.id}>
          <SwitchRow label={d.name} value={d.id in picked} disabled={full && !(d.id in picked)} onValueChange={(on) => { setNames((n) => ({ ...n, [d.id]: d.name })); toggle(d.id, on); }} />
          {d.id in picked ? <TextField label={t('fleet.requests.problem')} value={picked[d.id]} onChangeText={(v) => setPicked((now) => ({ ...now, [d.id]: v }))} maxLength={300} testID={`problem-${d.id}`} /> : null}
        </Card>
      ))}
      {send.error ? <ErrorBanner error={send.error} /> : null}
      <Button title={t('fleet.requests.send')} testID="send-request" loading={send.isPending} disabled={!ready} onPress={() => send.mutate()} />
    </View>
  );
}

export function RequestScreen({ organisationId, requestId }: { organisationId: string; requestId: string }) {
  const { lang, auth } = useFleet();
  const qc = useQueryClient();
  const path = { organization_id: organisationId, request_id: requestId };
  const org = useQuery({ queryKey: ['fleet', organisationId, 'org', lang], queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}', { params: { path: { organization_id: organisationId }, query: { lang } } })) });
  const q = useQuery({ queryKey: ['fleet', organisationId, 'request', requestId, lang], queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}/requests/{request_id}', { params: { path, query: { lang } } })) });
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSettled: () => void qc.invalidateQueries({ queryKey: ['fleet', organisationId] }) });
  return (
    <Screen>
      {q.isPending ? <Loading /> : null}
      {q.isError ? <RetryBlock error={q.error} hasCache={!!q.data} onRetry={() => void q.refetch()} /> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      {q.data ? (
        <RequestBody
          request={q.data}
          write={!!org.data && canWrite(org.data)}
          pending={act.isPending}
          onAward={(quoteId) => act.mutate(() => call(auth.client.POST('/v1/organizations/{organization_id}/requests/{request_id}/quotes/{quote_id}/award', { params: { path: { ...path, quote_id: quoteId }, query: { lang } } })))}
          onConfirm={(lineId, agree) => act.mutate(() => call(auth.client.POST('/v1/organizations/{organization_id}/requests/{request_id}/confirm', { params: { path, query: { lang } }, body: { line_ids: [lineId], agree } })))}
          onCancel={() => act.mutate(() => call(auth.client.POST('/v1/organizations/{organization_id}/requests/{request_id}/cancel', { params: { path, query: { lang } } })))}
        />
      ) : null}
    </Screen>
  );
}

export function RequestBody({ request: r, write, pending, onAward, onConfirm, onCancel }: { request: GroupRequest; write: boolean; pending: boolean; onAward: (quoteId: string) => void; onConfirm: (lineId: string, agree: boolean) => void; onCancel: () => void }) {
  const { t, th } = useFleet();
  const chosen = r.quotes.find((x) => x.id === r.accepted_quote_id);
  const started = r.lines.some((l) => l.done_at);
  const stoppable = r.status === 'open' || (r.status === 'awarded' && r.lines.some((l) => l.status === 'pending'));
  return (
    <>
      <Heading>{r.title}</Heading>
      <Muted>{`${t(`fleet.requests.status.${r.status}`)}${r.status === 'open' ? ` · ${t('fleet.requests.until', { date: day(r.expires_at) })}` : ''}`}</Muted>
      {r.note ? <Text style={{ color: th.text }}>{r.note}</Text> : null}
      {chosen?.shop?.contact_phone ? <Banner kind="info">{t('fleet.requests.contact', { name: chosen.shop.name, phone: chosen.shop.contact_phone })}</Banner> : null}
      {write && r.lines.some((l) => l.status === 'done') ? <Muted>{t('fleet.requests.confirmHint')}</Muted> : null}
      {r.lines.map((l) => {
        const amount = chosen?.lines.find((x) => x.line_id === l.id)?.amount;
        return (
          <Card key={l.id}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{deviceName(l)}</Text>
            <Text style={{ color: th.text }}>{l.problem}</Text>
            <Muted>{`${t(`fleet.requests.lineStatus.${l.status}`)}${amount ? ` · ${money(amount, 'RWF')}` : ''}`}</Muted>
            {l.shop_note ? <Text style={{ color: th.text }}>{l.shop_note}</Text> : null}
            {write && l.status === 'done' ? (
              <>
                <Button title={t('fleet.requests.confirmWork')} testID={`confirm-${l.id}`} loading={pending} onPress={() => onConfirm(l.id, true)} />
                <Button title={t('fleet.requests.notDone')} variant="ghost" onPress={() => onConfirm(l.id, false)} />
              </>
            ) : null}
          </Card>
        );
      })}
      <Heading>{t('fleet.requests.quotes')}</Heading>
      {r.quotes.length === 0 ? <Muted>{t('fleet.requests.noQuotes')}</Muted> : null}
      {write && r.status === 'open' && r.quotes.length ? <Muted>{t('fleet.requests.chooseHint')}</Muted> : null}
      {r.quotes.map((quote) => (
        <Card key={quote.id}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{`${quote.shop?.name ?? ''} · ${money(quote.total, quote.currency)}`}</Text>
          <Muted>{t('fleet.requests.quoteMeta', { priced: quote.priced_devices, days: quote.days, warranty: quote.warranty_days })}</Muted>
          {quote.note ? <Text style={{ color: th.text }}>{quote.note}</Text> : null}
          {r.lines.map((l) => {
            const amount = quote.lines.find((x) => x.line_id === l.id)?.amount;
            return <Muted key={l.id}>{`${deviceName(l)}: ${amount ? money(amount, quote.currency) : t('fleet.requests.notPriced')}`}</Muted>;
          })}
          {write && r.status === 'open' && quote.status === 'offered' && quote.shop ? <Button title={t('fleet.requests.choose')} testID={`award-${quote.id}`} loading={pending} onPress={() => onAward(quote.id)} /> : null}
        </Card>
      ))}
      {write && stoppable ? <Button title={t(started ? 'fleet.requests.stop' : 'fleet.requests.cancel')} variant="danger" onPress={onCancel} /> : null}
    </>
  );
}
