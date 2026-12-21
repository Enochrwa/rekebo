'use client';

import { useTranslations } from 'next-intl';
import { useSyncExternalStore } from 'react';

export const isAndroidPhone = (userAgent: string): boolean => /Android/i.test(userAgent) && /Mobile/i.test(userAgent);

/** Play Store card for signed-in Android phones. Hidden unless the listing URL is configured. */
export function GetApp({ url = process.env.NEXT_PUBLIC_PLAY_STORE_URL, userAgent, variant = 'home' }: { url?: string; userAgent?: string; variant?: 'home' | 'shop' }) {
  const t = useTranslations();
  // The browser decides after hydration; the server render never shows the card.
  const android = useSyncExternalStore(
    () => () => undefined,
    () => isAndroidPhone(userAgent ?? navigator.userAgent),
    () => false,
  );
  if (!url || !android) return null;
  return (
    <a href={url} rel="noopener" className="block rounded-lg border border-teal-600 bg-teal-50 p-3">
      <span className="block font-semibold">{t(variant === 'shop' ? 'home.getAppShop' : 'home.getApp')}</span>
      <span className="block text-sm text-gray-700">{t(variant === 'shop' ? 'home.getAppShopHint' : 'home.getAppHint')}</span>
    </a>
  );
}
