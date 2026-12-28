import type { components } from '@rekebo/api-client';
import { FLEET_TEMPLATE, parseFleetSheet } from '@rekebo/validators';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Share, View } from 'react-native';
import { newKey } from '@/features/parts/common';
import { call } from '@/lib/call';
import { Banner, Button, ErrorBanner, Muted, TextField } from '@/ui';
import { useFleet, useIntentKey, type Organisation } from './common';

type Result = components['schemas']['ImportOut'];

/** Cells copied from a spreadsheet app paste as tabs, so no file picker is needed. */
export function ImportSheet({ org }: { org: Organisation }) {
  const { t, auth } = useFleet();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const [text, setText] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const sheet = useMemo(() => parseFleetSheet(text), [text]);
  const send = useMutation({
    mutationFn: (how: { dry_run: boolean; skip_invalid: boolean }) => {
      const body = { rows: sheet.rows, ...how };
      // The check is asked again each time: what it finds depends on what is already there.
      const key = how.dry_run ? newKey() : keyFor(body);
      return call(auth.client.POST('/v1/organizations/{organization_id}/imports', { params: { path: { organization_id: org.id }, header: { 'Idempotency-Key': key } }, body }));
    },
    onSuccess: (found) => {
      if (!found.dry_run) keyFor.done();
      setResult(found);
      if (!found.dry_run && found.created) void qc.invalidateQueries({ queryKey: ['fleet', org.id] });
    },
  });
  const added = result && !result.dry_run && result.created > 0;
  return (
    <View style={{ gap: 12 }}>
      <Muted>{t('fleet.import.intro')}</Muted>
      <Button title={t('fleet.import.template')} variant="ghost" onPress={() => void Share.share({ message: FLEET_TEMPLATE })} />
      <TextField label={t('fleet.import.paste')} value={text} onChangeText={(v) => { setText(v); setResult(null); }} multiline autoCapitalize="none" autoCorrect={false} style={{ minHeight: 140, textAlignVertical: 'top' }} testID="import-text" />
      {sheet.problem && text.trim() ? <Banner kind="error">{t(`fleet.import.problems.${sheet.problem}`)}</Banner> : null}
      {sheet.rows.length ? <Muted>{t('fleet.import.found', { count: sheet.rows.length })}</Muted> : null}
      {sheet.ignored.length ? <Muted>{t('fleet.import.ignored', { names: sheet.ignored.join(', ') })}</Muted> : null}
      {send.error ? <ErrorBanner error={send.error} /> : null}
      {added ? <Banner kind="success">{t('fleet.import.done', { count: result.created })}</Banner> : (
        <Button title={t('fleet.import.check')} testID="import-check" loading={send.isPending} disabled={!sheet.rows.length} onPress={() => send.mutate({ dry_run: true, skip_invalid: false })} />
      )}
      {result?.dry_run ? <Banner kind="info">{t('fleet.import.ready', { count: result.created, total: result.total })}</Banner> : null}
      {result?.departments_added.length ? <Muted>{t('fleet.import.newDepartments', { names: result.departments_added.join(', ') })}</Muted> : null}
      {result?.errors.length ? (
        <Banner kind="error">{result.errors.slice(0, 20).map((e) => `${t('fleet.import.rowError', { row: e.row, column: t(`fleet.import.columns.${e.field}`) })}: ${t(`problems.${e.code}`)}`).join('\n')}</Banner>
      ) : null}
      {result?.dry_run && result.created > 0 ? (
        <Button title={result.errors.length ? t('fleet.import.confirmValid', { count: result.created }) : t('fleet.import.confirm')} testID="import-confirm" loading={send.isPending} onPress={() => send.mutate({ dry_run: false, skip_invalid: result.errors.length > 0 })} />
      ) : null}
    </View>
  );
}
