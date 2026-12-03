'use client';

import { unwrap } from '@rekebo/api-client';
import { useLocale, useTranslations } from 'next-intl';
import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { messageFor } from '@/features/auth/errors';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';

const LANGS = ['rw', 'en', 'fr'] as const;

export function ProfileForm() {
  const t = useTranslations();
  const auth = useAuthManager();
  const router = useRouter();
  const locale = useLocale();
  const { user } = useAuthState();
  const [name, setName] = useState(user?.display_name ?? '');
  const [lang, setLang] = useState<string>(user?.lang ?? locale);
  const [status, setStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [errorKey, setErrorKey] = useState<string>('errors.generic');

  async function save(e: FormEvent) {
    e.preventDefault();
    setStatus('saving');
    try {
      const me = unwrap(
        await auth.client.PATCH('/v1/me', {
          body: { display_name: name.trim() || null, lang: lang as (typeof LANGS)[number] },
        }),
      );
      auth.setUser(me);
      // The UI language follows the profile: cookie → server re-renders in the new locale.
      document.cookie = `NEXT_LOCALE=${lang}; path=/; max-age=31536000; samesite=lax`;
      setStatus('saved');
      if (lang !== locale) router.refresh();
    } catch (err) {
      setErrorKey(messageFor(err).key);
      setStatus('error');
    }
  }

  return (
    <form onSubmit={save} className="space-y-4" aria-labelledby="profile-h">
      <h2 id="profile-h" className="text-lg font-semibold">
        {t('account.profileTitle')}
      </h2>
      <p className="text-sm text-gray-600">
        {t('account.phone')}: <span className="font-mono">{user?.identifiers[0]?.masked}</span>
      </p>
      <Field label={t('account.displayName')} placeholder={t('account.displayNamePlaceholder')} maxLength={80} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
      <div className="space-y-1">
        <label htmlFor="lang" className="block text-sm font-medium text-gray-800">
          {t('account.language')}
        </label>
        <select id="lang" value={lang} onChange={(e) => setLang(e.target.value)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3">
          {LANGS.map((l) => (
            <option key={l} value={l}>
              {t(`account.languages.${l}`)}
            </option>
          ))}
        </select>
      </div>
      {status === 'error' ? <Alert kind="error">{t(errorKey)}</Alert> : null}
      {status === 'saved' ? <Alert kind="success">{t('account.saved')}</Alert> : null}
      <Button type="submit" loading={status === 'saving'}>
        {t('account.save')}
      </Button>
    </form>
  );
}
