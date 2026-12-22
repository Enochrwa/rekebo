'use client';

import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';

type Section = { h: string; p: string };

/** Public legal text (S11-07). Shows a "draft" banner until counsel has approved it and
 *  NEXT_PUBLIC_LEGAL_REVIEWED=true is set for the build (docs/delivery/human-tasks.md). */
export function LegalPage({ doc }: { doc: 'privacy' | 'terms' }) {
  const t = useTranslations('legal');
  const sections = t.raw(`${doc}.sections`) as Section[];
  const reviewed = process.env['NEXT_PUBLIC_LEGAL_REVIEWED'] === 'true';
  const email = process.env['NEXT_PUBLIC_PRIVACY_EMAIL'] ?? 'privacy@rekebo.com';
  const date = process.env['NEXT_PUBLIC_LEGAL_UPDATED'] ?? '';
  return (
    <main className="mx-auto max-w-2xl space-y-5 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t(`${doc}.title`)}</h1>
      {reviewed ? null : <Alert kind="info">{t('draftNotice')}</Alert>}
      {date ? <p className="text-sm text-gray-600">{t(`${doc}.updated`, { date })}</p> : null}
      {sections.map((s) => (
        <section key={s.h} className="space-y-1">
          <h2 className="text-lg font-semibold">{s.h}</h2>
          <p className="leading-relaxed text-gray-800">{s.p.replace('{email}', email)}</p>
        </section>
      ))}
    </main>
  );
}
