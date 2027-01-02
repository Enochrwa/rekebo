import { TruthLabel } from '@/components/ui/truth-label';
import { messages, translate } from '@rekebo/i18n';
import type { components } from '@rekebo/api-client';

type Data = components['schemas']['PublicTechnicianOut'];
type Locale = keyof typeof messages;

/** One technician's page, rendered with no hooks so the public page can ship without JavaScript. */
export function PassportCard({ data, locale = 'rw' }: { data: Data; locale?: Locale }) {
  const m = messages[locale] ?? messages.rw;
  const t = (key: string, values?: Record<string, string | number>) => translate(m, `technician.public.${key}`, values);
  const j = data.jobs;
  return (
    <article className="rk-card space-y-4">
      <header className="space-y-1">
        <h2 className="rk-section-title">{data.display_name}</h2>
        {data.headline ? <p>{data.headline}</p> : null}
        <p className="text-sm text-[var(--text-muted)]">#{data.public_code}{data.started_year ? ` · ${t('since', { year: data.started_year })}` : ''}{data.languages.length ? ` · ${data.languages.join(', ').toUpperCase()}` : ''}</p>
      </header>
      {data.bio ? <p className="whitespace-pre-wrap text-sm">{data.bio}</p> : null}
      {data.skills.length ? <p className="text-sm"><strong>{t('skills')}:</strong> {data.skills.join(', ')}</p> : null}
      <section>
        <h3 className="font-semibold">{t('jobs')} <span className="text-xs font-normal text-[var(--text-muted)]">({t('measured')})</span></h3>
        {j.total === 0 ? <p className="text-sm text-[var(--text-muted)]">{t('noJobs')}</p> : (
          <>
            <p className="text-sm">{t('jobsLine', { total: j.total, confirmed: j.confirmed, shops: j.shops })}{j.since_month ? ` · ${t('sinceMonth', { month: j.since_month })}` : ''}</p>
            <ul className="mt-1 text-sm">{j.by_category.map((c) => <li key={c.category}>{c.category}: {c.count}</li>)}</ul>
            {j.on_time_percent !== null ? <p className="text-sm">{t('onTime', { percent: j.on_time_percent })}</p> : null}
          </>
        )}
        {data.rating ? <p className="text-sm">★ {data.rating.average} ({data.rating.count})</p> : null}
      </section>
      {data.credentials.length ? (
        <section>
          <h3 className="font-semibold">{t('credentials')}</h3>
          <ul className="space-y-1 text-sm">{data.credentials.map((c) => <li key={c.id}>{c.title}{c.issuer ? ` · ${c.issuer}` : ''}{c.year ? ` · ${c.year}` : ''} <TruthLabel kind={c.truth_label} label={t(c.truth_label)} /></li>)}</ul>
        </section>
      ) : null}
      {data.endorsements.length ? (
        <section>
          <h3 className="font-semibold">{t('endorsed')}</h3>
          <ul className="text-sm">{data.endorsements.map((e) => <li key={e.shop.slug}><a className="text-[var(--accent)] underline" href={`/${e.shop.slug}`}>{e.shop.name}</a></li>)}</ul>
        </section>
      ) : null}
      <p className="text-xs text-[var(--text-muted)]">{t('privacy')}</p>
    </article>
  );
}
