import { messages, isLocale, negotiateLocale } from '@rekebo/i18n';
import { cookies, headers } from 'next/headers';
import { getRequestConfig } from 'next-intl/server';

/** Locale is never part of shop URLs (ADR-0009): cookie → Accept-Language → default (rw). */
export default getRequestConfig(async () => {
  const fromCookie = (await cookies()).get('NEXT_LOCALE')?.value;
  const locale = isLocale(fromCookie)
    ? fromCookie
    : negotiateLocale((await headers()).get('accept-language'));
  return { locale, messages: messages[locale] };
});
