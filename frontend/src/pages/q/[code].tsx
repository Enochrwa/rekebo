import { createApiClient } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import Link from 'next/link';
import { apiBaseUrl } from '@/lib/env';

/** QR sticker target: resolve the kit code to its shop and redirect. Zero client JS. */
export const config = { maxDuration: 10, unstable_runtimeJS: false };

interface Props { locale: string }

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const code = String(params?.['code'] ?? '').toUpperCase();
  const client = createApiClient({
    baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0',
    fetch: ((r: Request) => fetch(r, { signal: AbortSignal.timeout(5000) })) as typeof fetch,
  });
  const result = /^[0-9A-Z]{8}$/.test(code) ? await client.GET('/v1/public/qr/{code}', { params: { path: { code } } }) : null;
  res.setHeader('Cache-Control', 'no-store');
  if (result?.data?.slug) return { redirect: { destination: `/${result.data.slug}`, permanent: false } };
  if (result && result.response.status !== 404) throw new Error(`qr resolve failed: ${result.response.status}`);
  res.statusCode = 404;
  res.setHeader('X-Robots-Tag', 'noindex');
  return { props: { locale } };
};

export default function QrNotFound({ locale }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (k: string) => translate(m, k);
  return (
    <>
      <Head><title>{t('duka.qrUnknownTitle')}</title><meta name="robots" content="noindex" /></Head>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
        <h1 className="text-2xl font-bold">{t('duka.qrUnknownTitle')}</h1>
        <p className="text-gray-700">{t('duka.qrUnknownBody')}</p>
        <Link href="/find" className="inline-flex min-h-12 items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white">{t('find.title')}</Link>
      </main>
    </>
  );
}
