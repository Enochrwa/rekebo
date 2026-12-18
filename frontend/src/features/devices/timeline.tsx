import { dayLabel, detailLines, type PassportEvent, type T } from './lib';

/** The history, newest first, each entry with its honesty label. Pure markup: also used on pages without JavaScript. */
export function Timeline({ events, t }: { events: readonly PassportEvent[]; t: T }) {
  if (events.length === 0) return <p className="text-gray-600">{t('passport.detail.noHistory')}</p>;
  return (
    <ol className="space-y-3" data-testid="passport-timeline">
      {events.map((e) => {
        const lines = detailLines(e, t);
        return (
          <li key={e.id} className={`rounded-lg border p-3 ${e.corrected ? 'border-gray-200 bg-gray-50 text-gray-500' : 'border-gray-200'}`}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{t(`passport.event.${e.type}`)}</span>
              <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${e.truth_label === 'inspected' || e.truth_label === 'measured' ? 'bg-teal-50 text-teal-900' : 'bg-gray-100 text-gray-800'}`}>{t(`passport.truth.${e.truth_label}`)}</span>
              {e.corrected ? <span className="text-xs">{t('passport.corrected')}</span> : null}
              {e.own ? <span className="text-xs text-teal-800">{t('passport.detail.own')}</span> : null}
            </div>
            <p className="text-sm text-gray-600">
              {dayLabel(e.occurred_at)}
              {e.shop ? ` · ${t('passport.by_shop', { shop: e.shop.name })}${e.shop.verified ? ` · ${t('passport.verifiedShop')}` : ''}` : ` · ${t(`passport.by.${e.recorded_by}`)}`}
            </p>
            {lines.length ? <p className="text-sm">{lines.join(' · ')}</p> : null}
          </li>
        );
      })}
    </ol>
  );
}

export function ChainBadge({ chain, t }: { chain: { verified: boolean; events: number }; t: T }) {
  return (
    <p role="status" className={`rounded-lg p-3 text-sm font-medium ${chain.verified ? 'bg-teal-50 text-teal-900' : 'bg-red-50 text-danger'}`}>
      {chain.verified ? t('passport.detail.chainOk') : t('passport.detail.chainBad')} <span className="font-normal">({t('passport.detail.chainCount', { n: chain.events })})</span>
    </p>
  );
}
