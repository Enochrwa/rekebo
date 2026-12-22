import { createApiClient, type components } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import Link from 'next/link';
import { TruthLabel, type TruthKind } from '@/components/ui/truth-label';
import { ImpactFigure, type Impact } from '@/features/care/profile-view';
import { apiBaseUrl } from '@/lib/env';

/** Know Your Device, the public index (S12-01). Server rendered, no client JavaScript: the
 *  search box is a plain GET form. */
export const config = { maxDuration: 10, unstable_runtimeJS: false };

type Model = components['schemas']['ModelSummaryOut'];
interface Props { locale: string; q: string; models: Model[]; impact: Impact | null }

const LABELS: TruthKind[] = ['measured', 'inspected', 'reported', 'manufacturer', 'estimated'];

export const getServerSideProps: GetServerSideProps<Props> = async ({ query, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const client = createApiClient({ baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0', fetch: ((r: Request) => fetch(r, { signal: AbortSignal.timeout(5000) })) as typeof fetch });
  const q = String(query['q'] ?? '').slice(0, 40);
  const [list, impact] = await Promise.all([
    client.GET('/v1/device-catalogue', { params: { query: { lang: locale as 'rw', ...(q ? { q } : {}) } } }),
    client.GET('/v1/impact'),
  ]);
  if (!list.data) throw new Error(`catalogue fetch failed: ${list.response.status}`);
  res.setHeader('Vary', 'Cookie, Accept-Language');
  res.setHeader('Cache-Control', 'private, max-age=300');
  return { props: { locale, q, models: list.data, impact: impact.data ?? null } };
};

export default function Catalogue({ locale, q, models, impact }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (key: string, values?: Record<string, string | number>) => translate(m, key, values);
  return (
    <>
      <Head>
        <title>{t('care.catalogue.title')}</title>
        <meta name="description" content={t('care.catalogue.intro')} />
      </Head>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-6">
        <h1 className="text-2xl font-bold">{t('care.catalogue.title')}</h1>
        <p className="text-sm text-gray-600">{t('care.catalogue.intro')}</p>
        <form method="get" className="flex gap-2">
          <input name="q" defaultValue={q} maxLength={40} aria-label={t('care.catalogue.search')} placeholder={t('care.catalogue.search')} className="min-h-12 w-full rounded-lg border border-gray-300 px-3" />
          <button type="submit" className="min-h-12 rounded-lg bg-teal-600 px-4 font-semibold text-white">{t('care.catalogue.go')}</button>
        </form>
        {models.length === 0 ? <p>{t('care.catalogue.empty')}</p> : null}
        <ul className="space-y-2">
          {models.map((x) => (
            <li key={x.slug}>
              <Link href={`/devices/${x.slug}`} className="block min-h-12 rounded-lg border border-gray-200 p-3">
                <span className="font-semibold">{x.brand} {x.name}</span>
                <span className="block text-sm text-gray-600">{x.category}</span>
              </Link>
            </li>
          ))}
        </ul>
        {impact?.devices ? <ImpactFigure impact={impact} t={t} /> : null}
        <section className="space-y-2">
          <h2 className="font-semibold">{t('care.catalogue.legend')}</h2>
          <dl className="space-y-1 text-sm">
            {LABELS.map((k) => (
              <div key={k} className="flex items-start gap-2">
                <dt><TruthLabel kind={k} label={t(`truth.${k}`)} /></dt>
                <dd>{t(`care.truthHelp.${k}`)}</dd>
              </div>
            ))}
          </dl>
        </section>
      </main>
    </>
  );
}
