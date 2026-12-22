import { createApiClient } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import Link from 'next/link';
import { ProfileView, type Profile } from '@/features/care/profile-view';
import { apiBaseUrl } from '@/lib/env';

/** One published model page: facts with their labels, plus what shops actually repair. */
export const config = { maxDuration: 10, unstable_runtimeJS: false };

interface Props { locale: string; data: Profile | null }

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const client = createApiClient({ baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0', fetch: ((r: Request) => fetch(r, { signal: AbortSignal.timeout(5000) })) as typeof fetch });
  const r = await client.GET('/v1/device-catalogue/{slug}', { params: { path: { slug: String(params?.['slug'] ?? '') }, query: { lang: locale as 'rw' } } });
  res.setHeader('Vary', 'Cookie, Accept-Language');
  res.setHeader('Cache-Control', 'private, max-age=300');
  if (r.response.status === 404) res.statusCode = 404;
  else if (!r.data) throw new Error(`model fetch failed: ${r.response.status}`);
  return { props: { locale, data: r.data ?? null } };
};

export default function ModelPage({ locale, data }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (key: string, values?: Record<string, string | number>) => translate(m, key, values);
  const name = data ? `${data.brand} ${data.name}` : t('problems.model.not_found');
  return (
    <>
      <Head><title>{name}</title></Head>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-6">
        <Link href="/devices" className="text-sm text-teal-800 underline">{t('care.catalogue.back')}</Link>
        <h1 className="text-2xl font-bold">{name}</h1>
        {data ? <ProfileView profile={data} t={t} /> : null}
      </main>
    </>
  );
}
