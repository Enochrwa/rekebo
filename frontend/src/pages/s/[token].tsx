import { createApiClient, type components } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import { dayLabel, identifierLines } from '@/features/devices/lib';
import { ChainBadge, Timeline } from '@/features/devices/timeline';
import { apiBaseUrl } from '@/lib/env';
import { ValueSummary } from '@/features/tradein/value';

/** A private share link: what the owner chose to show, until it expires or is revoked. */
export const config = { maxDuration: 10, unstable_runtimeJS: false };

type Shared = components['schemas']['SharedPassportOut'];
type Resale = components['schemas']['ResaleViewOut'];
interface Props { locale: string; data: Shared | null; resale: Resale | null }

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const client = createApiClient({ baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0', fetch: ((r: Request) => fetch(r, { signal: AbortSignal.timeout(5000) })) as typeof fetch });
  const r = await client.GET('/v1/public/shared/{token}', { params: { path: { token: String(params?.token ?? '') }, query: { lang: locale as 'rw' } } });
  res.setHeader('Vary', 'Cookie, Accept-Language');
  res.setHeader('Cache-Control', 'private, no-store');
  res.setHeader('X-Robots-Tag', 'noindex');
  res.setHeader('Referrer-Policy', 'no-referrer');
  if (r.response.status === 404) res.statusCode = 404;
  else if (!r.data) throw new Error(`shared passport fetch failed: ${r.response.status}`);
  // The value is extra: if it cannot be read, the history the owner shared still shows.
  let resale: Resale | null = null;
  if (r.data?.scope.includes('value')) {
    const v = await client.GET('/v1/public/shared/{token}/value', { params: { path: { token: String(params?.token ?? '') } } }).catch(() => null);
    resale = v?.data ?? null;
  }
  return { props: { locale, data: r.data ?? null, resale } };
};

export default function SharedPassportPage({ locale, data, resale }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (key: string, values?: Record<string, string | number>) => translate(m, key, values);
  return (
    <>
      <Head><title>{t('passport.public.title')}</title><meta name="robots" content="noindex" /><meta name="referrer" content="no-referrer" /></Head>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-6">
        <h1 className="text-2xl font-bold">{t('passport.public.title')}</h1>
        {!data ? <p>{t('passport.public.notFound')}</p> : (
          <>
            <p className="text-lg font-semibold">{[data.brand, data.model_name].filter(Boolean).join(' ') || data.category}</p>
            <p className="text-sm text-gray-600">{[data.category, ...identifierLines(data, t)].join(' · ')}</p>
            <p className="text-sm">{t('passport.public.shared', { date: dayLabel(data.expires_at) })}</p>
            <ChainBadge chain={data.chain} t={t} />
            {resale ? (
              <section className="space-y-2 rounded-lg border border-gray-200 p-3">
                <h2 className="text-lg font-semibold">{t('value.title')}</h2>
                <ValueSummary value={resale.value} t={t} />
                {resale.shop_records !== null ? <p className="text-sm">{t('value.shopRecords', { count: resale.shop_records })}</p> : null}
              </section>
            ) : null}
            {data.scope.includes('history') || data.scope.includes('health') ? <Timeline events={data.events} t={t} /> : null}
            <p className="text-sm text-gray-600">{t('passport.public.sharedNote')}</p>
          </>
        )}
      </main>
    </>
  );
}
