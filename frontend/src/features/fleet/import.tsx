'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { FLEET_TEMPLATE, parseFleetSheet } from '@rekebo/validators';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useMemo, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { download, useIntentKey, type Organisation } from './common';

type Result = components['schemas']['ImportOut'];

export function ImportSheet({ org }: { org: Organisation }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const [text, setText] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const sheet = useMemo(() => parseFleetSheet(text), [text]);
  const change = (next: string) => { setText(next); setResult(null); };
  const send = useMutation({
    mutationFn: async (how: { dry_run: boolean; skip_invalid: boolean }) => {
      const body = { rows: sheet.rows, ...how };
      // The check is asked again each time: what it finds depends on what is already there.
      const key = how.dry_run ? crypto.randomUUID() : keyFor(body);
      return unwrap(await auth.client.POST('/v1/organizations/{organization_id}/imports', { params: { path: { organization_id: org.id }, header: { 'Idempotency-Key': key } }, body }));
    },
    onSuccess: (found) => {
      if (!found.dry_run) keyFor.done();
      setResult(found);
      if (!found.dry_run && found.created) void qc.invalidateQueries({ queryKey: ['fleet', org.id] });
    },
  });
  const added = result && !result.dry_run && result.created > 0;
  return (
    <section className="space-y-3">
      <p className="text-sm text-gray-600">{t('fleet.import.intro')}</p>
      <Button variant="secondary" onClick={() => download('rekebo-devices-template.csv', FLEET_TEMPLATE)}>{t('fleet.import.template')}</Button>
      <label className={fieldLabel}>{t('fleet.import.file')}<input className={`${field} py-3`} type="file" accept=".csv,.tsv,.txt,text/csv,text/tab-separated-values" onChange={(e) => void e.target.files?.[0]?.text().then(change)} /></label>
      <label className={fieldLabel}>{t('fleet.import.paste')}<textarea className={`${field} py-2 font-mono text-xs`} rows={6} value={text} onChange={(e) => change(e.target.value)} /></label>
      {sheet.problem && text.trim() ? <Alert kind="error">{t(`fleet.import.problems.${sheet.problem}`)}</Alert> : null}
      {sheet.rows.length ? <p className="text-sm">{t('fleet.import.found', { count: sheet.rows.length })}</p> : null}
      {sheet.ignored.length ? <p className="text-sm text-gray-600">{t('fleet.import.ignored', { names: sheet.ignored.join(', ') })}</p> : null}
      <Problem error={send.error} />
      {added ? <Alert kind="success">{t('fleet.import.done', { count: result.created })}</Alert> : (
        <Button loading={send.isPending} disabled={!sheet.rows.length} onClick={() => send.mutate({ dry_run: true, skip_invalid: false })}>{t('fleet.import.check')}</Button>
      )}
      {result ? <ImportReport result={result} pending={send.isPending} onImport={(skip) => send.mutate({ dry_run: false, skip_invalid: skip })} /> : null}
    </section>
  );
}

export function ImportReport({ result, pending, onImport }: { result: Result; pending: boolean; onImport: (skipInvalid: boolean) => void }) {
  const t = useTranslations() as unknown as T;
  return (
    <div className="space-y-2">
      {result.dry_run ? <Alert kind="info">{t('fleet.import.ready', { count: result.created, total: result.total })}</Alert> : null}
      {result.departments_added.length ? <p className="text-sm">{t('fleet.import.newDepartments', { names: result.departments_added.join(', ') })}</p> : null}
      {result.errors.length ? (
        <ul className="space-y-1 text-sm text-danger">
          {result.errors.slice(0, 50).map((e) => (
            <li key={`${e.row}-${e.field}`}>{t('fleet.import.rowError', { row: e.row, column: t(`fleet.import.columns.${e.field}`) })}: {t(`problems.${e.code}`)}</li>
          ))}
        </ul>
      ) : null}
      {result.dry_run && result.created > 0 ? (
        <Button loading={pending} onClick={() => onImport(result.errors.length > 0)}>
          {result.errors.length ? t('fleet.import.confirmValid', { count: result.created }) : t('fleet.import.confirm')}
        </Button>
      ) : null}
    </div>
  );
}
