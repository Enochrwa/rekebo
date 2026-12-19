import { createApiClient, type components } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import { PassportCard } from '@/features/technician/passport-card';
import { apiBaseUrl } from '@/lib/env';

/** A technician's page: what their QR or link opens. No JavaScript, no customer data, no amounts. */
export const config = { maxDuration: 10, unstable_runtimeJS: false };

interface Props { locale: string; data: components['schemas']['PublicTechnicianOut'] | null }

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const client = createApiClient({ baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0', fetch: ((r: Request) => fetch(r, { signal: AbortSignal.timeout(5000) })) as typeof fetch });
  const r = await client.GET('/v1/public/t/{code}', { params: { path: { code: String(params?.['code'] ?? '') }, query: { lang: locale as 'rw' } } });
  res.setHeader('Vary', 'Cookie, Accept-Language');
  res.setHeader('Cache-Control', 'private, no-store');
  res.setHeader('X-Robots-Tag', 'noindex');
  if (r.response.status === 404) res.statusCode = 404;
  else if (!r.data) throw new Error(`technician fetch failed: ${r.response.status}`);
  return { props: { locale, data: r.data ?? null } };
};

export default function TechnicianPage({ locale, data }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (key: string) => translate(m, key);
  return (
    <>
      <Head><title>{t('technician.public.title')}</title><meta name="robots" content="noindex" /></Head>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-6">
        <h1 className="text-2xl font-bold">{t('technician.public.title')}</h1>
        {data ? <PassportCard data={data} locale={locale as keyof typeof messages} /> : <p>{t('technician.public.notFound')}</p>}
      </main>
    </>
  );
}
