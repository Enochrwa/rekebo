import { messages, isLocale, negotiateLocale } from '@rekebo/i18n';
import { cookies, headers } from 'next/headers';
import { getRequestConfig } from 'next-intl/server';

import { LOCALE_HEADER } from '@/lib/locale-routes';

/** Locale is never part of shop URLs (ADR-0009). Platform pages may carry it (S28-02), then:
 * address → cookie → Accept-Language → default (rw). */
export default getRequestConfig(async () => {
  const fromAddress = (await headers()).get(LOCALE_HEADER);
  const fromCookie = fromAddress ?? (await cookies()).get('NEXT_LOCALE')?.value;
  const locale = isLocale(fromCookie)
    ? fromCookie
    : negotiateLocale((await headers()).get('accept-language'));
  return { locale, messages: messages[locale] };
});
