'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { MAX_ITEM_PHOTOS, previewTitle, validateAnswers, validatePrices, type ItemOut, type Template } from './validation';

type FromTemplateIn = components['schemas']['FromTemplateIn'];

/**
 * "Photo to listing" without AI: pick a template → answer 2-3 questions → add a photo → price.
 * `submit` decides which endpoint is used (shop owner vs field agent).
 */
export function TemplateFlow({ submit, onDone }: { submit: (body: FromTemplateIn) => Promise<ItemOut>; onDone: (item: ItemOut) => void }) {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const [tpl, setTpl] = useState<Template | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [price, setPrice] = useState({ min: '', max: '' });
  const [showErrors, setShowErrors] = useState(false);

  const templates = useQuery({
    queryKey: ['templates', locale],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/catalog/templates', { params: { query: { lang: apiLang() } } })),
  });
  const create = useMutation({ mutationFn: submit, onSuccess: onDone });

  if (!tpl) {
    return (
      <section aria-labelledby="tpl-pick" className="space-y-3">
        <h2 id="tpl-pick" className="rk-section-title">{t('catalogue.template.pick')}</h2>
        <p className="text-sm text-[var(--text-muted)]">{t('catalogue.template.pickHint')}</p>
        {templates.isPending ? <p role="status" className="text-[var(--text-muted)]">…</p> : null}
        {templates.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
        <ul className="space-y-2">
          {(templates.data ?? []).map((x) => (
            <li key={x.id}>
              <button type="button" onClick={() => setTpl(x)} className="rk-card flex min-h-14 w-full flex-col items-start justify-center text-left hover:bg-gray-50">
                <span className="font-semibold">{x.title_pattern.replace(/\{\w+\}/g, '…').replace(/\s+/g, ' ')}</span>
                <span className="text-sm text-[var(--text-muted)]">{x.category.name} · {t(`catalogue.types.${x.type}`)}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    );
  }

  const errors = validateAnswers(tpl.fields, answers);
  const prices = validatePrices(price);
  const valid = Object.keys(errors).length === 0 && !prices.error;
  const title = previewTitle(tpl.title_pattern, answers);

  return (
    <form
      className="space-y-5"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        setShowErrors(true);
        if (!valid) return;
        create.mutate({
          template_id: tpl.id, lang: apiLang(),
          answers: Object.fromEntries(Object.entries(answers).filter(([, v]) => v.trim())),
          photo_media_ids: photos.map((p) => p.id), price_min: prices.min, price_max: prices.max, status: 'active',
        });
      }}
    >
      <button type="button" className="text-sm text-[var(--accent)] underline" onClick={() => setTpl(null)}>← {t('catalogue.template.change')}</button>
      <h2 className="rk-section-title">{tpl.category.name} · {t(`catalogue.types.${tpl.type}`)}</h2>
      {tpl.fields.map((f) => {
        const err = showErrors ? errors[f.key] : undefined;
        const msg = err ? t(`problems.${err}`) : null;
        return f.kind === 'select' ? (
          <label key={f.key} className="block space-y-1 text-sm font-medium text-gray-800">
            {f.label}{f.required ? ' *' : ''}
            <select value={answers[f.key] ?? ''} onChange={(e) => setAnswers({ ...answers, [f.key]: e.target.value })} aria-invalid={err ? true : undefined} className="rk-input">
              <option value="">{t('catalogue.template.choose')}</option>
              {(f.options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
            {msg ? <span role="alert" className="block text-sm text-danger">{msg}</span> : null}
          </label>
        ) : (
          <Field key={f.key} label={`${f.label}${f.required ? ' *' : ''}`} value={answers[f.key] ?? ''} maxLength={60} error={msg} onChange={(e) => setAnswers({ ...answers, [f.key]: e.target.value })} />
        );
      })}
      <p className="rk-panel text-sm"><span className="text-[var(--text-muted)]">{t('catalogue.template.titlePreview')}: </span><strong>{title || '…'}</strong></p>
      <MultiPhoto auth={auth} purpose="shop_photo" value={photos} onChange={setPhotos} max={MAX_ITEM_PHOTOS} label={t('catalogue.photos')} />
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('catalogue.priceMin')} inputMode="numeric" value={price.min} onChange={(e) => setPrice({ ...price, min: e.target.value })} />
        <Field label={t('catalogue.priceMax')} inputMode="numeric" value={price.max} onChange={(e) => setPrice({ ...price, max: e.target.value })} />
      </div>
      {showErrors && prices.error ? <Alert kind="error">{t(prices.error === 'order' ? 'catalogue.priceOrder' : 'catalogue.priceInvalid')}</Alert> : null}
      {create.isError ? <Alert kind="error">{t(problemRef(create.error).key, problemRef(create.error).values)}</Alert> : null}
      <Button type="submit" loading={create.isPending}>{t('catalogue.template.create')}</Button>
    </form>
  );
}
