import { normalisePhone } from '@rekebo/validators';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { ScrollView, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Chip, ErrorBanner, Heading, Muted, TextField, useTheme } from '@/ui';
import { QuoteFields } from './BuilderScreen';
import { draftProblem, emptyQuote, money, newKey, quoteTotal, toBody } from './model';
import { QrCode } from './QrCode';

/** A customer is at the counter. They approve on their own phone, so the shop shows a QR code or shares a link. */
export function WalkInScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [phone, setPhone] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [districtId, setDistrictId] = useState('');
  const [description, setDescription] = useState('');
  const [quote, setQuote] = useState(emptyQuote);
  const attempt = useRef(newKey());
  const options = useQuery({ queryKey: ['request-options', locale], queryFn: () => call(auth.client.GET('/v1/public/request-options', { params: { query: { lang: locale } } })) });
  const districts = useQuery({ queryKey: ['districts', locale], queryFn: () => call(auth.client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang: locale } } })) });
  const e164 = normalisePhone(phone);
  const ready = !!e164 && !!categoryId && description.trim().length >= 10 && draftProblem(quote) === null;
  const create = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/walk-ins', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': attempt.current }, query: { lang: locale } }, body: { ...toBody(quote), customer_phone: e164 as string, category_id: categoryId, district_id: districtId || null, description: description.trim(), send: true } })),
  });
  const out = create.data;
  if (out) {
    return (
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }}>
        <Heading>{t('quotes.walkIn.showQr')}</Heading>
        <Text style={{ color: th.text, fontSize: 24, fontWeight: '800' }}>{money(out.quote.total_amount, out.quote.currency)}</Text>
        <Muted>{t('quotes.walkIn.qrHelp')}</Muted>
        {out.track_url ? <QrCode value={out.track_url} label={t('quotes.walkIn.showQr')} /> : null}
        {out.track_url ? <Text selectable style={{ color: th.text }}>{out.track_url}</Text> : null}
        {out.track_url ? <Button title={t('quotes.walkIn.copyLink')} onPress={() => void Share.share({ message: out.track_url as string })} testID="share-link" /> : null}
        <Button title={t('quotes.walkIn.done')} variant="secondary" onPress={() => { create.reset(); setPhone(''); setDescription(''); setQuote(emptyQuote()); attempt.current = newKey(); }} />
      </ScrollView>
    );
  }
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('quotes.walkIn.title')}</Heading>
      <Banner>{t('quotes.walkIn.intro')}</Banner>
      <TextField label={t('quotes.walkIn.phone')} keyboardType="phone-pad" value={phone} onChangeText={setPhone} />
      <Text style={{ color: th.text, fontWeight: '600' }}>{t('quotes.walkIn.device')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {(options.data ?? []).map((o) => <Chip key={o.id} label={o.name} selected={categoryId === o.id} onPress={() => setCategoryId(o.id)} />)}
      </View>
      <TextField label={t('quotes.walkIn.describe')} multiline maxLength={600} value={description} onChangeText={setDescription} />
      <Text style={{ color: th.text, fontWeight: '600' }}>{t('quotes.walkIn.district')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {(districts.data ?? []).map((d) => <Chip key={d.id} label={d.name} selected={districtId === d.id} onPress={() => setDistrictId(d.id)} />)}
      </View>
      <QuoteFields value={quote} onChange={setQuote} />
      {create.isError ? <ErrorBanner error={create.error} /> : null}
      <Button title={`${t('quotes.walkIn.create')} · ${money(quoteTotal(quote))}`} disabled={!ready} loading={create.isPending} onPress={() => create.mutate()} testID="create-walk-in" />
    </ScrollView>
  );
}
