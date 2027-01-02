import { Badge, TierBadge } from '../../components/ui/badge';
import { buttonClass } from '../../components/ui/button';
import { isVerifiedTier } from '../../components/ui/card';
import { Pattern } from '../../components/ui/pattern';
import { directionsUrl, telHref, whatsappChat } from '../shop/share';
import { openStatus, weekdayName } from '../shop/hours';
import { PublicReviewsSection, type PublicReviews } from '../reviews/public-reviews';
import { PublicArrivalsSection, type PublicArrivals } from '../arrivals/public-arrivals';
import { PublicNewsSection, type PublicNews } from '../social/public-news';
import { PublicStoriesSection, type PublicStories } from '../community/public-stories';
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
export function DukaView({ biz, t, locale, now, items = [], nextCursor = null, reviews = null, news = null, arrivals = null, drops = null, tab = 'shop', stories = null, views = {}, pixelBase }: { biz: PublicBusiness; t: T; locale: string; now: Date; items?: PublicItem[]; nextCursor?: string | null; reviews?: PublicReviews | null; news?: PublicNews | null; arrivals?: PublicArrivals | null; drops?: PublicArrivals | null; tab?: 'shop' | 'posts'; stories?: PublicStories | null; views?: Record<string, number>; pixelBase?: string | undefined }) {
  const cover = variants(biz.cover);
  const logo = variants(biz.logo);
  const status = openStatus(biz.hours, biz.timezone, now);
  const today = new Date(now.toLocaleString('en-US', { timeZone: biz.timezone })).getDay();
  const todayIdx = (today + 6) % 7; // JS Sunday=0 → Monday=0
  const call = biz.contact_phone;
  const wa = biz.whatsapp_phone ?? biz.contact_phone;
  const byDay = Array.from({ length: 7 }, (_, d) => biz.hours.filter((h) => h.weekday === d));
  const hasHours = biz.hours.length > 0;

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 pb-28">
      {cover['w960'] ? (
        <img
          src={cover['w960'].url}
          srcSet={srcSet(cover, ['w480', 'w960', 'w1600'])}
          sizes="(min-width: 672px) 672px, 100vw"
          width={cover['w960'].width}
          height={cover['w960'].height}
          alt=""
          fetchPriority="high"
          className="aspect-[16/9] w-full bg-gray-100 object-cover sm:rounded-b-3xl"
        />
      ) : (
        <Pattern seed={biz.slug} className="aspect-[16/9] sm:rounded-b-3xl" />
      )}

      <header className={`rk-card relative z-10 mx-3 -mt-14 space-y-3 ${isVerifiedTier(biz.verification_tier) ? 'rk-verified' : ''}`}>
        <div className="flex items-start gap-3">
          {logo['sq128'] ? (
            <img src={logo['sq128'].url} width={64} height={64} alt="" className="size-16 shrink-0 rounded-2xl border border-gray-200 bg-white object-cover" />
          ) : null}
          <div className="min-w-0">
            <h1 className="rk-title">{biz.name}</h1>
            <p className="mt-1 text-gray-600">
              {biz.area.name}
              {biz.area.parent_name ? `, ${biz.area.parent_name}` : ''}
              {biz.address_hint ? ` · ${biz.address_hint}` : ''}
            </p>
          </div>
        </div>
        <p className="flex flex-wrap items-center gap-2">
          {hasHours ? (
            <Badge tone={status.open ? 'good' : 'plain'}>
              {status.open ? t('duka.openNow') : t('duka.closedNow')}
              {status.open && status.until ? ` · ${t('duka.closesAt', { time: status.until })}` : ''}
              {!status.open && status.next
                ? ` · ${t('duka.opensAt', { day: weekdayName(status.next.weekday, locale, 'short'), time: status.next.time })}`
                : ''}
            </Badge>
          ) : null}
          {/* Honest labelling: an unverified shop says so (docs: truth labels). */}
          <TierBadge tier={biz.verification_tier} t={t} />
        </p>
      </header>

      {news ? (
        <nav aria-label={biz.name} className="rk-tabs mx-3">
          <a href={`/${biz.slug}`} aria-current={tab === 'shop' ? 'page' : undefined}>{t('community.tabShop')}</a>
          <a href={`/${biz.slug}?tab=posts`} aria-current={tab === 'posts' ? 'page' : undefined}>{t('community.tabPosts')}</a>
        </nav>
      ) : null}

      {tab === 'posts' && news ? (
        <>
          {stories ? <PublicStoriesSection data={stories} t={t} pixelBase={pixelBase} /> : null}
          <PublicNewsSection data={news} slug={biz.slug} t={t} views={views} pixelBase={pixelBase} />
        </>
      ) : (
        <>
      {biz.categories.length > 0 ? (
        <section aria-labelledby="duka-services" className="px-4 pt-4">
          <h2 id="duka-services" className="rk-section-title mb-3">{t('duka.services')}</h2>
          <ul className="flex flex-wrap gap-2">
            {biz.categories.map((c) => (
              <li key={c.id}><Badge>{c.name}</Badge></li>
            ))}
          </ul>
        </section>
      ) : null}

      <PublicArrivalsSection onSale={arrivals} coming={drops} t={t} />
      <Catalogue items={items} nextCursor={nextCursor} slug={biz.slug} t={t} locale={locale} now={now} />
      {reviews ? <PublicReviewsSection data={reviews} t={t} /> : null}
        </>
      )}

      {biz.description ? (
        <section aria-labelledby="duka-about" className="px-4 pt-4">
          <h2 id="duka-about" className="rk-section-title mb-3">{t('duka.about')}</h2>
          <p className="whitespace-pre-line text-gray-800">{biz.description}</p>
        </section>
      ) : null}

      {hasHours ? (
        <section aria-labelledby="duka-hours" className="px-4 pt-4">
          <h2 id="duka-hours" className="rk-section-title mb-3">{t('duka.hours')}</h2>
          <div className="rk-card !py-3">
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
          </div>
        </section>
      ) : null}

      {biz.photos.length > 0 ? (
        <section aria-labelledby="duka-photos" className="px-4 pt-4">
          <h2 id="duka-photos" className="rk-section-title mb-3">{t('duka.photos')}</h2>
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
        <nav aria-label="Contact" className="rk-topbar fixed inset-x-0 bottom-0 z-20 border-t border-gray-200 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
          <ul className="mx-auto flex max-w-2xl gap-2">
            {call ? <li className="flex-1"><a href={telHref(call)} className={buttonClass('primary', 'w-full')}>{t('duka.call')}</a></li> : null}
            {wa ? <li className="flex-1"><a href={whatsappChat(wa, t('duka.greeting', { name: biz.name }))} rel="noopener" className={buttonClass('whatsapp', 'w-full')}>{t('duka.whatsapp')}</a></li> : null}
            {biz.location ? <li className="flex-1"><a href={directionsUrl(biz.location.lat, biz.location.lng)} rel="noopener" className={buttonClass('secondary', 'w-full')}>{t('duka.directions')}</a></li> : null}
          </ul>
        </nav>
      ) : null}
    </main>
  );
}
