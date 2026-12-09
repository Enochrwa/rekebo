import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { messages, translate as sharedTranslate, type Locale, type Messages, type Values } from '@rekebo/i18n';
import { deviceLocale } from './locale';

export type { Values };

/** Shared implementation (packages/i18n) so web and mobile resolve strings identically. */
export function translate(msgs: Messages, key: string, values?: Values): string {
  return sharedTranslate(msgs, key, values);
}

let currentLocale: Locale = 'rw';
/** For non-React callers (the API client's Accept-Language). */
export const getCurrentLocale = (): Locale => currentLocale;

interface I18n {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: (key: string, values?: Values) => string;
}
const Ctx = createContext<I18n | null>(null);

export function I18nProvider({ children, initial }: { children: ReactNode; initial?: Locale }) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    currentLocale = initial ?? deviceLocale();
    return currentLocale;
  });
  const setLocale = useCallback((l: Locale) => {
    currentLocale = l;
    setLocaleState(l);
  }, []);
  const value = useMemo<I18n>(
    () => ({ locale, setLocale, t: (key, values) => translate(messages[locale], key, values) }),
    [locale, setLocale],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18n {
  const v = useContext(Ctx);
  if (!v) throw new Error('useI18n must be used inside <I18nProvider>');
  return v;
}
