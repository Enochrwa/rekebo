import { Pattern } from '../../components/ui/pattern';
import { directionsUrl, telHref, whatsappChat } from '../shop/share';
import { openStatus, weekdayName } from '../shop/hours';
import { PublicReviewsSection, type PublicReviews } from '../reviews/public-reviews';
import { PublicArrivalsSection, type PublicArrivals } from '../arrivals/public-arrivals';
import { PublicNewsSection, type PublicNews } from '../social/public-news';
import { Catalogue, type PublicItem } from './catalogue';
import type { PublicBusiness } from './meta';

type T = (key: string, values?: Record<string, string | number>) => string;
type Variants = Record<string, { url: string; width: number; height: number }>;

const variants = (m: { variants: Record<string, unknown> } | null | undefined) => (m?.variants ?? {}) as Variants;

function srcSet(v: Variants, names: string[]): string | undefined {
  const parts = names.flatMap((n) => (v[n] ? [`${v[n].url} ${v[n].width}w`] : []));
  return parts.length ? parts.join(', ') : undefined;
}

/**
 * The public Duka page. Deliberately a plain server component with no client JS: it must load fast
 * on a 3G phone (budget ≤ 150 KB first load) and be fully usable if scripts never arrive.
 */
export function DukaView({ biz, t, locale, now, items = [], nextCursor = null, reviews = null, news = null, arrivals = null, drops = null }: { biz: PublicBusiness; t: T; locale: string; now: Date; items?: PublicItem[]; nextCursor?: string | null; reviews?: PublicReviews | null; news?: PublicNews | null; arrivals?: PublicArrivals | null; drops?: PublicArrivals | null }) {
  const cover = variants(biz.cover);
  const logo = variants(biz.logo);
  const status = openStatus(biz.hours, biz.timezone, now);
  const today = new Date(now.toLocaleString('en-US', { timeZone: biz.timezone })).getDay();
  const todayIdx = (today + 6) % 7; // JS Sunday=0 → Monday=0
  const call = biz.contact_phone;
  const wa = biz.whatsapp_phone ?? biz.contact_phone;
  const byDay = Array.from({ length: 7 }, (_, d) => biz.hours.filter((h) => h.weekday === d));
  const hasHours = biz.hours.length > 0;
  const tierKey = `duka.tier.${biz.verification_tier}`;

  return (
    <main className="mx-auto max-w-2xl pb-28">
      {cover['w960'] ? (
        <img
          src={cover['w960'].url}
          srcSet={srcSet(cover, ['w480', 'w960', 'w1600'])}
          sizes="(min-width: 672px) 672px, 100vw"
          width={cover['w960'].width}
          height={cover['w960'].height}
          alt=""
          fetchPriority="high"
          className="aspect-[16/9] w-full bg-gray-100 object-cover"
        />
      ) : (
        <Pattern seed={biz.slug} className="aspect-[16/9]" />
      )}

      <header className={`flex items-start gap-3 px-4 pb-4 pt-4 ${biz.verification_tier === 'verified' || biz.verification_tier === 'trusted' ? 'rk-verified' : ''}`}>
        {logo['sq128'] ? (
          <img src={logo['sq128'].url} width={64} height={64} alt="" className="size-16 shrink-0 rounded-xl border border-gray-200 bg-white object-cover" />
        ) : null}
        <div className="min-w-0 space-y-1">
          <h1 className="text-2xl font-bold leading-tight">{biz.name}</h1>
          <p className="text-gray-600">
            {biz.area.name}
            {biz.area.parent_name ? `, ${biz.area.parent_name}` : ''}
            {biz.address_hint ? ` · ${biz.address_hint}` : ''}
          </p>
          <p className="flex flex-wrap items-center gap-2 text-sm">
            {hasHours ? (
              <span className={`rounded-full px-2 py-0.5 font-medium ${status.open ? 'bg-leaf-50 text-leaf-900' : 'bg-gray-100 text-gray-700'}`}>
                {status.open ? t('duka.openNow') : t('duka.closedNow')}
                {status.open && status.until ? ` · ${t('duka.closesAt', { time: status.until })}` : ''}
                {!status.open && status.next
                  ? ` · ${t('duka.opensAt', { day: weekdayName(status.next.weekday, locale, 'short'), time: status.next.time })}`
                  : ''}
              </span>
            ) : null}
            {/* Honest labelling: an unverified shop says so (docs: truth labels). */}
            <span className="rounded-full border border-gray-300 px-2 py-0.5 text-gray-700">{t(tierKey)}</span>
          </p>
        </div>
      </header>

      {biz.categories.length > 0 ? (
        <section aria-labelledby="duka-services" className="px-4 pt-6">
          <h2 id="duka-services" className="mb-2 text-lg font-semibold">{t('duka.services')}</h2>
          <ul className="flex flex-wrap gap-2">
            {biz.categories.map((c) => (
              <li key={c.id} className="rounded-full bg-teal-50 px-3 py-1 text-sm text-teal-900">{c.name}</li>
            ))}
          </ul>
        </section>
      ) : null}

      <PublicArrivalsSection onSale={arrivals} coming={drops} t={t} />
      {news ? <PublicNewsSection data={news} slug={biz.slug} t={t} /> : null}
      <Catalogue items={items} nextCursor={nextCursor} slug={biz.slug} t={t} locale={locale} now={now} />
      {reviews ? <PublicReviewsSection data={reviews} t={t} /> : null}

      {biz.description ? (
        <section aria-labelledby="duka-about" className="px-4 pt-6">
          <h2 id="duka-about" className="mb-2 text-lg font-semibold">{t('duka.about')}</h2>
          <p className="whitespace-pre-line text-gray-800">{biz.description}</p>
        </section>
      ) : null}

      {hasHours ? (
        <section aria-labelledby="duka-hours" className="px-4 pt-6">
          <h2 id="duka-hours" className="mb-2 text-lg font-semibold">{t('duka.hours')}</h2>
          <table className="w-full text-left">
            <tbody>
              {byDay.map((slots, d) => (
                <tr key={d} className={d === todayIdx ? 'font-semibold' : ''} aria-current={d === todayIdx ? 'date' : undefined}>
                  <th scope="row" className="py-1 pr-4 font-[inherit]">{weekdayName(d, locale)}</th>
                  <td className="py-1">
                    {slots.length ? slots.map((h) => `${h.opens}–${h.closes}`).join(', ') : t('duka.closedAllDay')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      {biz.photos.length > 0 ? (
        <section aria-labelledby="duka-photos" className="px-4 pt-6">
          <h2 id="duka-photos" className="mb-2 text-lg font-semibold">{t('duka.photos')}</h2>
          <ul className="grid grid-cols-2 gap-2">
            {biz.photos.map((p) => {
              const v = variants(p);
              const main = v['w480'];
              return main ? (
                <li key={p.id}>
                  <img src={main.url} srcSet={srcSet(v, ['w480', 'w960'])} sizes="(min-width: 672px) 336px, 50vw" width={main.width} height={main.height} loading="lazy" alt="" className="aspect-[4/3] w-full rounded-lg bg-gray-100 object-cover" />
                </li>
              ) : null;
            })}
          </ul>
        </section>
      ) : null}

      <p className="px-4 pt-10 text-center text-sm text-gray-500">{t('duka.poweredBy')}</p>

      {call || wa || biz.location ? (
        <nav aria-label="Contact" className="fixed inset-x-0 bottom-0 border-t border-gray-200 bg-white px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
          <ul className="mx-auto flex max-w-2xl gap-2">
            {call ? <li className="flex-1"><a href={telHref(call)} className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('duka.call')}</a></li> : null}
            {wa ? <li className="flex-1"><a href={whatsappChat(wa, t('duka.greeting', { name: biz.name }))} rel="noopener" className="flex min-h-12 items-center justify-center rounded-lg bg-leaf-700 font-semibold text-white">{t('duka.whatsapp')}</a></li> : null}
            {biz.location ? <li className="flex-1"><a href={directionsUrl(biz.location.lat, biz.location.lng)} rel="noopener" className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold text-gray-900">{t('duka.directions')}</a></li> : null}
          </ul>
        </nav>
      ) : null}
    </main>
  );
}
