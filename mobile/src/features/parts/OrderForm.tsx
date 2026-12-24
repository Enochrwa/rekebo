import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, ErrorBanner, Heading, Muted, TextField } from '@/ui';
import { newKey } from './common';
import { toOrder, validOrder, type OrderDraft } from './orders-model';

/** Ask the ticked suppliers, or (with none ticked) let the server pick up to five. */
export function OrderForm({ businessId, categoryId, modelId, partIds, defaultTitle, hint, onSent }: { businessId: string; categoryId: string; modelId: string | undefined; partIds: string[]; defaultTitle: string; hint: string; onSent: () => void }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [title, setTitle] = useState<string | null>(null);
  const [quantity, setQuantity] = useState('1');
  const [maxPrice, setMaxPrice] = useState('');
  const [note, setNote] = useState('');
  // One key per exact request, so a retry never asks twice.
  const intent = useRef({ for: '', key: '' });
  const draft: OrderDraft = { categoryId, modelId, partIds, title: (title ?? defaultTitle).slice(0, 120), quantity, maxPrice, note };
  const send = useMutation({
    mutationFn: () => {
      const body = toOrder(draft);
      const what = JSON.stringify(body);
      if (intent.current.for !== what) intent.current = { for: what, key: newKey() };
      return call(auth.client.POST('/v1/businesses/{business_id}/part-orders', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': intent.current.key }, query: { lang: locale } }, body }));
    },
    onSuccess: () => {
      intent.current = { for: '', key: '' };
      void qc.invalidateQueries({ queryKey: ['biz', businessId, 'part-orders'] });
      onSent();
    },
  });
  return (
    <Card testID="order-form">
      <View style={{ gap: 8 }}>
        <Heading>{t('partOrders.new')}</Heading>
        <Muted>{hint}</Muted>
        {categoryId ? null : <Muted>{t('partOrders.needCategory')}</Muted>}
        <TextField label={t('partOrders.what')} value={draft.title} onChangeText={setTitle} maxLength={120} testID="order-title" />
        <TextField label={t('partOrders.quantity')} value={quantity} onChangeText={setQuantity} keyboardType="number-pad" maxLength={2} testID="order-quantity" />
        <TextField label={t('partOrders.maxPrice')} value={maxPrice} onChangeText={setMaxPrice} keyboardType="number-pad" maxLength={10} testID="order-max-price" />
        <TextField label={t('partOrders.note')} value={note} onChangeText={setNote} maxLength={200} testID="order-note" />
        <Button title={t('partOrders.send')} disabled={!validOrder(draft)} loading={send.isPending} onPress={() => send.mutate()} testID="order-send" />
        {send.error ? <ErrorBanner error={send.error} /> : null}
        {send.data ? <Banner kind="success">{tt('partOrders.sent', { count: send.data.lines.length })}</Banner> : null}
      </View>
    </Card>
  );
}
