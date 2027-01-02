'use client';

import { useParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { canManageCatalogue, useShop } from '@/features/dashboard/shop-shell';
import { VerificationPanel } from '@/features/verification/verification-panel';

export default function VerificationPage() {
  const id = useParams<{ id: string }>()?.id ?? '';
  const t = useTranslations();
  const shop = useShop(id);
  if (!shop.data) return null;
  if (!canManageCatalogue(shop.data.my_role)) return <main className="rk-page"><Alert kind="info">{t('dashboard.ownersOnly')}</Alert></main>;
  return (
    <main className="rk-page">
      <h2 className="rk-section-title">{t('dashboard.tabs.verification')}</h2>
      <VerificationPanel businessId={id} isOwner={shop.data.my_role === 'owner'} />
    </main>
  );
}
