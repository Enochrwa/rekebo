import { locales, messages } from '@rekebo/i18n';
import { getTranslations } from 'next-intl/server';
import { ButtonLink } from '@/components/ui/button';
import { Pattern } from '@/components/ui/pattern';
import { HomeCta } from '@/features/auth/home-cta';
import { HomeNow } from '@/features/home/home-now';
import { localisedMetadata } from '@/lib/page-metadata';

export const generateMetadata = () => localisedMetadata('/');

const STEPS = ['ask', 'compare', 'repair', 'collect'] as const;

export default async function Home() {
  const t = await getTranslations();
  return (
    <main>
      <div className="rk-sky">
        <div className="mx-auto flex max-w-2xl flex-col gap-4 px-5 pt-9">
          <h1 className="rk-title !text-[clamp(2.5rem,12vw,4rem)] !leading-[1.02]">{t('app.tagline').split(/(?<=\.)\s+/).map((line) => <span key={line} className="block">{line} </span>)}</h1>
          <p className="rk-sky-muted max-w-md text-lg">{t('homePage.intro')}</p>
          <div className="flex flex-wrap gap-3 pt-2">
            <ButtonLink href="/request" variant="sun" className="min-h-14 flex-1 sm:flex-none sm:px-8">{t('homePage.ask')}</ButtonLink>
            <ButtonLink href="/find" variant="secondary" className="min-h-14 flex-1 sm:flex-none sm:px-8">{t('homePage.find')}</ButtonLink>
          </div>
        </div>
        <Pattern seed="rekebo" className="rk-pattern-night -mt-2 block h-40 sm:h-56" />
      </div>
      <div className="rk-page">
        <HomeNow />
        <hr className="rk-seam home-seam" />
        <section aria-labelledby="how-h" className="space-y-4">
          <h2 id="how-h" className="rk-section-title">{t('homePage.howTitle')}</h2>
          <ol className="rk-steps">
            {STEPS.map((s) => (
              <li key={s}>
                <p className="font-semibold">{t(`homePage.how.${s}Title`)}</p>
                <p className="text-gray-600">{t(`homePage.how.${s}Body`)}</p>
              </li>
            ))}
          </ol>
        </section>
        <HomeCta />
        <section aria-label={t('homePage.languages')}>
          <ul className="flex justify-center gap-3">
            {locales.map((l) => (
              <li key={l}>
                <a href={`/${l}`} hrefLang={l} lang={l} className="rk-menu-link">{messages[l].common.hello}</a>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
