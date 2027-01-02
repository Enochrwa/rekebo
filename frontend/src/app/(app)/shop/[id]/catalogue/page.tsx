'use client';

import { useParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { ItemList } from '@/features/catalogue/item-list';
import { canManageCatalogue, useShop } from '@/features/dashboard/shop-shell';
import { Alert } from '@/components/ui/alert';

export default function CataloguePage() {
  const id = useParams<{ id: string }>()?.id ?? '';
  const t = useTranslations();
  const shop = useShop(id);
  if (!shop.data) return null;
  if (!canManageCatalogue(shop.data.my_role)) return <main className="rk-page"><Alert kind="info">{t('dashboard.ownersOnly')}</Alert></main>;
  return <main className="rk-page"><h2 className="rk-section-title">{t('dashboard.tabs.catalogue')}</h2><ItemList businessId={id} /></main>;
}
