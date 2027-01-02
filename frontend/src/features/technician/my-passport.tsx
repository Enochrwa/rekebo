'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { whatsappShare } from '@/features/shop/share';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { useCategories } from '@/features/common/categories';
import { PassportCard } from './passport-card';

type Mine = components['schemas']['MyPassportOut'];
const KINDS = ['certificate', 'training', 'apprenticeship', 'award'] as const;
const LANGS = ['rw', 'en', 'fr', 'sw'] as const;

const KEY = ['me', 'technician'];

/** "My Technician Passport": loads the profile, then hands it to the editor as its first state. */
export function MyTechnicianPassport() {
  const tr = useTranslations();
  const auth = useAuthManager();
  const q = useQuery({ queryKey: KEY, queryFn: async () => unwrap(await auth.client.GET('/v1/me/technician-profile', { params: { query: { lang: apiLang() } } })) as Mine });
  if (q.isError) return <main className="mx-auto max-w-md p-6"><Alert kind="error">{tr(problemRef(q.error).key as never)}</Alert></main>;
  if (!q.data) return <main className="mx-auto max-w-md p-6"><p role="status">…</p></main>;
  return <Editor key={q.data.profile?.id ?? 'new'} mine={q.data} />;
}

function Editor({ mine }: { mine: Mine }) {
  const tt = useTranslations('technician');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const cats = useCategories();
  const key = KEY;
  const p = mine.profile;
  const [name, setName] = useState(p?.display_name ?? '');
  const [headline, setHeadline] = useState(p?.headline ?? '');
  const [bio, setBio] = useState(p?.bio ?? '');
  const [year, setYear] = useState(p?.started_year ? String(p.started_year) : '');
  const [skills, setSkills] = useState<string[]>(p?.skill_category_ids ?? []);
  const [langs, setLangs] = useState<string[]>(p?.languages ?? []);
  const [pub, setPub] = useState(p?.visibility === 'public');
  const [shops, setShops] = useState(p?.show_shops ?? false);
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/me/technician-profile', { body: { display_name: name.trim(), headline: headline.trim() || null, bio: bio.trim() || null, skill_category_ids: skills, languages: langs as never, started_year: year ? Number(year) : null, visibility: pub ? 'public' : 'hidden', show_shops: shops } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const [kind, setKind] = useState<(typeof KINDS)[number]>('certificate');
  const [title, setTitle] = useState('');
  const [issuer, setIssuer] = useState('');
  const add = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/technician-profile/credentials', { body: { kind, title: title.trim(), issuer: issuer.trim() || null } })),
    onSuccess: () => { setTitle(''); setIssuer(''); return qc.invalidateQueries({ queryKey: key }); },
  });
  const drop = useMutation({
    mutationFn: async (id: string) => { await auth.client.DELETE('/v1/me/technician-profile/credentials/{credential_id}', { params: { path: { credential_id: id } } }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const err = [save.error, add.error, drop.error].find(Boolean);
  return (
    <main className="mx-auto max-w-md space-y-6 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('title')}</h1>
      <p className="text-sm text-gray-600">{tt('intro')}</p>
      <section className="space-y-3" aria-labelledby="prof-h">
        <h2 id="prof-h" className="text-lg font-semibold">{tt('profile')}</h2>
        <Field label={tt('name')} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
        <Field label={tt('headline')} value={headline} maxLength={120} onChange={(e) => setHeadline(e.target.value)} />
        <label className="block space-y-1 text-sm font-medium">{tt('bio')}<textarea className="min-h-24 w-full rounded-lg border border-gray-300 p-3 text-base" maxLength={600} value={bio} onChange={(e) => setBio(e.target.value)} /></label>
        <Field label={tt('since')} inputMode="numeric" value={year} onChange={(e) => setYear(e.target.value.replace(/\D/g, '').slice(0, 4))} />
        <fieldset className="space-y-1"><legend className="text-sm font-medium">{tt('skills')}</legend>
          <div className="flex flex-wrap gap-2">
            {(cats.data ?? []).filter((c) => c.kind !== 'product').map((c) => <button key={c.id} type="button" aria-pressed={skills.includes(c.id)} onClick={() => setSkills(toggle(skills, c.id))} className={`min-h-12 rounded-lg px-3 text-sm ${skills.includes(c.id) ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{c.name}</button>)}
          </div>
        </fieldset>
        <fieldset className="space-y-1"><legend className="text-sm font-medium">{tt('languages')}</legend>
          <div className="flex flex-wrap gap-2">{LANGS.map((l) => <button key={l} type="button" aria-pressed={langs.includes(l)} onClick={() => setLangs(toggle(langs, l))} className={`min-h-12 min-w-12 rounded-lg px-3 text-sm uppercase ${langs.includes(l) ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{l}</button>)}</div>
        </fieldset>
        <label className="flex min-h-12 items-center gap-3"><input type="checkbox" checked={pub} onChange={(e) => setPub(e.target.checked)} /> {tt('public')}</label>
        <label className="flex min-h-12 items-center gap-3"><input type="checkbox" checked={shops} onChange={(e) => setShops(e.target.checked)} /> {tt('showShops')}</label>
        <Button disabled={name.trim().length < 2} loading={save.isPending} onClick={() => save.mutate()}>{tt('save')}</Button>
      </section>
      {p ? (
        <>
          <section className="space-y-3" aria-labelledby="cred-h">
            <h2 id="cred-h" className="text-lg font-semibold">{tt('credentials.title')}</h2>
            <p className="text-sm text-gray-600">{tt('credentials.hint')}</p>
            <ul className="space-y-2">
              {p.credentials.map((c) => (
                <li key={c.id} className="flex items-center justify-between gap-2 rounded-lg bg-gray-50 p-3 text-sm">
                  <span><strong>{c.title}</strong>{c.issuer ? ` · ${c.issuer}` : ''}<br /><span className="text-xs text-gray-600">{tt(`credentials.status.${c.status}`)}</span></span>
                  <Button variant="ghost" className="!w-auto" onClick={() => drop.mutate(c.id)}>{tt('credentials.remove')}</Button>
                </li>
              ))}
            </ul>
            <label className="block space-y-1 text-sm font-medium">{tt('credentials.kind')}<select className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>{KINDS.map((k) => <option key={k} value={k}>{tt(`credentials.kinds.${k}`)}</option>)}</select></label>
            <Field label={tt('credentials.name')} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
            <Field label={tt('credentials.issuer')} value={issuer} maxLength={120} onChange={(e) => setIssuer(e.target.value)} />
            <Button variant="secondary" disabled={title.trim().length < 2} loading={add.isPending} onClick={() => add.mutate()}>{tt('credentials.add')}</Button>
          </section>
          <section className="space-y-3" aria-labelledby="share-h">
            <h2 id="share-h" className="text-lg font-semibold">{tt('share.title')}</h2>
            {p.visibility === 'public' ? (
              <>
                <p className="break-all text-sm">{p.public_url}</p>
                <a className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white" href={whatsappShare(tt('share.text', { url: p.public_url }))}>{tt('share.whatsapp')}</a>
              </>
            ) : <p className="text-sm text-gray-600">{tt('share.hidden')}</p>}
            {mine.preview ? <PassportCard data={mine.preview} /> : null}
          </section>
        </>
      ) : null}
      {err ? <Alert kind="error">{tr(problemRef(err).key as never)}</Alert> : null}
    </main>
  );
}
