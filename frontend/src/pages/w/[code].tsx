import { createApiClient } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import { apiBaseUrl } from '@/lib/env';

/** What a warranty card's QR code opens. No JavaScript, no personal data: shop, item and dates only. */
export const config = { maxDuration: 10, unstable_runtimeJS: false };

type Warranty = { public_code: string; shop_name: string; shop_slug: string; item: string; status: string; warranty: { days: number; state: string; ends_at: string | null }; covered_total: number; currency: string; passport_code?: string | null };
interface Props { locale: string; data: Warranty | null }

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const client = createApiClient({ baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0', fetch: ((r: Request) => fetch(r, { signal: AbortSignal.timeout(5000) })) as typeof fetch });
  const r = await client.GET('/v1/public/warranty/{code}', { params: { path: { code: String(params?.code ?? '') }, query: { lang: locale as 'rw' } } });
  res.setHeader('Vary', 'Cookie, Accept-Language');
  res.setHeader('Cache-Control', 'private, no-store');
  res.setHeader('X-Robots-Tag', 'noindex');
  if (r.response.status === 404) res.statusCode = 404;
  else if (!r.data) throw new Error(`warranty fetch failed: ${r.response.status}`);
  return { props: { locale, data: (r.data as Warranty | undefined) ?? null } };
};

export default function WarrantyPage({ locale, data }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (key: string, values?: Record<string, string | number>) => translate(m, key, values);
  return (
    <>
      <Head><title>{t('warrantyPage.title')}</title><meta name="robots" content="noindex" /></Head>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-6">
        <h1 className="text-2xl font-bold">{t('warrantyPage.title')}</h1>
        {!data ? <p>{t('warrantyPage.notFound')}</p> : (
          <>
            <p className="text-lg font-semibold">{t('warrantyPage.by', { shop: data.shop_name })}</p>
            <p>{data.item} · #{data.public_code}</p>
            <p className="text-lg">
              {data.warranty.state === 'none' ? t('repairs.warranty.none')
                : data.warranty.state === 'pending' ? t('warrantyPage.pending')
                : data.warranty.state === 'active' ? t('repairs.warranty.active', { date: new Date(data.warranty.ends_at ?? '').toISOString().slice(0, 10) })
                : t('repairs.warranty.expired', { date: new Date(data.warranty.ends_at ?? '').toISOString().slice(0, 10) })}
            </p>
            {data.passport_code ? <p><a className="font-semibold text-teal-800 underline" href={`/p/${data.passport_code}`}>{t('warrantyPage.passport')}</a></p> : null}
            <p className="text-sm text-gray-600">{t('warrantyPage.privacy')}</p>
          </>
        )}
      </main>
    </>
  );
}
