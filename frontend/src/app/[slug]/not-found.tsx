import { getTranslations } from 'next-intl/server';
import Link from 'next/link';

export default async function ShopNotFound() {
  const t = await getTranslations();
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-2xl font-bold">{t('duka.notFoundTitle')}</h1>
      <p className="text-gray-700">{t('duka.notFoundBody')}</p>
      <Link href="/" className="inline-flex min-h-12 items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white">
        {t('duka.backHome')}
      </Link>
    </main>
  );
}
