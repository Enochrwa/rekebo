import { locales, messages } from '@rekebo/i18n';
import { getTranslations } from 'next-intl/server';
import Link from 'next/link';
import { HomeCta } from '@/features/auth/home-cta';
import { localisedMetadata } from '@/lib/page-metadata';

export const generateMetadata = () => localisedMetadata('/');

export default async function Home() {
  const t = await getTranslations();
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 p-6">
      <h1 className="text-3xl font-bold text-teal-600">{t('app.name')}</h1>
      <p className="text-lg">{t('app.tagline')}</p>
      <Link href="/request" className="flex min-h-14 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">
        {t('requests.title')}
      </Link>
      <HomeCta />
      <section aria-label="Languages" className="rounded-lg border border-gray-200 p-4">
        <ul className="space-y-1">
          {locales.map((l) => (
            <li key={l}>
              <a href={`/${l}`} hrefLang={l} lang={l} className="inline-flex min-h-11 items-center gap-2">
                <span className="font-mono text-sm text-gray-500">{l}</span> {messages[l].common.hello}
              </a>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
