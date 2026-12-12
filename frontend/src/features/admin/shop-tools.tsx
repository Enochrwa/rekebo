'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { can } from '@/lib/permissions';
import { toReasonCode, validReason } from './rules';

const TIERS = ['none', 'basic', 'verified', 'trusted'] as const;
const STATUSES = ['active', 'suspended', 'closed'] as const;

/** Direct tier change and shop moderation — both require a short reason code and are audited. */
export function ShopTools({ businessId, initialTier = 'none', initialStatus = 'active' }: { businessId: string; initialTier?: string; initialStatus?: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const { user } = useAuthState();
  const [tier, setTier] = useState(initialTier);
  const [tierReason, setTierReason] = useState('');
  const [status, setStatus] = useState(initialStatus);
  const [statusReason, setStatusReason] = useState('');
  const path = { business_id: businessId };
  const tierMut = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/businesses/{business_id}/tier', { params: { path }, body: { tier: tier as 'none', reason: toReasonCode(tierReason) } })) });
  const statusMut = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/businesses/{business_id}/status', { params: { path }, body: { status: status as 'active', reason: toReasonCode(statusReason) } })) });
  const tiers = TIERS.filter((x) => x !== 'trusted' || can(user?.roles, 'verification.trusted'));
  const e1 = tierMut.error ? problemRef(tierMut.error) : null;
  const e2 = statusMut.error ? problemRef(statusMut.error) : null;
  return (
    <section aria-labelledby="tools-h" className="space-y-6 rounded-lg border border-gray-200 bg-white p-4">
      <h2 id="tools-h" className="text-lg font-semibold">{t('admin.tools.title')}</h2>
      {can(user?.roles, 'verification.grant') ? (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (validReason(toReasonCode(tierReason))) tierMut.mutate(); }}>
          <h3 className="font-medium">{t('admin.tools.tier')}</h3>
          <label className="block space-y-1 text-sm font-medium">{t('admin.tools.newTier')}
            <select value={tier} onChange={(e) => setTier(e.target.value)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">{tiers.map((x) => <option key={x} value={x}>{t(`duka.tier.${x}`)}</option>)}</select>
          </label>
          <Field label={t('admin.tools.reason')} hint={t('admin.tools.reasonHint')} value={tierReason} onChange={(e) => setTierReason(e.target.value)} />
          {e1 ? <Alert kind="error">{t(e1.key, e1.values)}</Alert> : null}
          {tierMut.isSuccess ? <Alert kind="success">{t('admin.tools.done')}</Alert> : null}
          <Button type="submit" loading={tierMut.isPending} disabled={!validReason(toReasonCode(tierReason))}>{t('admin.tools.changeTier')}</Button>
        </form>
      ) : null}
      {can(user?.roles, 'business.moderate') ? (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (validReason(toReasonCode(statusReason))) statusMut.mutate(); }}>
          <h3 className="font-medium">{t('admin.tools.moderation')}</h3>
          <label className="block space-y-1 text-sm font-medium">{t('admin.tools.status')}
            <select value={status} onChange={(e) => setStatus(e.target.value)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">{STATUSES.map((x) => <option key={x} value={x}>{t(`admin.tools.statuses.${x}`)}</option>)}</select>
          </label>
          <Field label={t('admin.tools.reason')} hint={t('admin.tools.reasonHint')} value={statusReason} onChange={(e) => setStatusReason(e.target.value)} />
          {e2 ? <Alert kind="error">{t(e2.key, e2.values)}</Alert> : null}
          {statusMut.isSuccess ? <Alert kind="success">{t('admin.tools.done')}</Alert> : null}
          <Button type="submit" variant="danger" loading={statusMut.isPending} disabled={!validReason(toReasonCode(statusReason))}>{t('admin.tools.changeStatus')}</Button>
        </form>
      ) : null}
    </section>
  );
}

/** Standalone entry: moderators type a shop id (from a queue row or audit entry). */
export function ShopToolsLookup() {
  const t = useTranslations();
  const [id, setId] = useState('');
  const [applied, setApplied] = useState('');
  const ok = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id.trim());
  return (
    <div className="space-y-4">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (ok) setApplied(id.trim()); }}>
        <Field label={t('admin.tools.shopId')} hint={t('admin.tools.shopIdHint')} value={id} onChange={(e) => setId(e.target.value)} />
        <Button type="submit" disabled={!ok}>{t('admin.tools.open')}</Button>
      </form>
      {applied ? <ShopTools key={applied} businessId={applied} /> : null}
    </div>
  );
}
