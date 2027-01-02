import { Hills } from '@/components/ui/hills';
import { locales, messages } from '@rekebo/i18n';
import { getTranslations } from 'next-intl/server';
import Link from 'next/link';
import { HomeCta } from '@/features/auth/home-cta';
import { localisedMetadata } from '@/lib/page-metadata';

export const generateMetadata = () => localisedMetadata('/');

export default async function Home() {
  const t = await getTranslations();
  return (
    <main className="mx-auto flex max-w-md flex-col gap-6 px-6 pt-8">
      <div aria-hidden="true" className="rk-mark" />
      <p className="font-semibold text-gray-600">{t('app.name')}</p>
      <h1 className="-mt-4 text-5xl font-bold leading-none">{t('app.tagline')}</h1>
      <hr className="rk-seam -mx-6" />
      <Link href="/request" className="flex min-h-14 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">
        {t('requests.title')}
      </Link>
      <HomeCta />
      <section aria-label="Languages">
        <ul className="flex justify-center gap-6">
          {locales.map((l) => (
            <li key={l}>
              <a href={`/${l}`} hrefLang={l} lang={l} className="inline-flex min-h-11 items-center gap-2">
                {messages[l].common.hello}
              </a>
            </li>
          ))}
        </ul>
      </section>
      <Hills seed="rekebo" className="-mx-6 aspect-[5/2] w-[calc(100%+3rem)] !bg-transparent" />
    </main>
  );
}
