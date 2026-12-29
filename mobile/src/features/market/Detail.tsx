import { useMutation, useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, Linking, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, useTheme } from '@/ui';
import { ListingCheki } from '@/features/cheki/Customer';
import { ChecksList, GradePair } from './common';

const REASONS = ['not_as_described', 'suspected_stolen', 'scam', 'already_sold', 'other'] as const;
const WEB = (process.env.EXPO_PUBLIC_WEB_URL ?? 'https://rekebo.com').replace(/\/$/, '');

export function ListingScreen({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [reporting, setReporting] = useState(false);
  const listing = useQuery({
    queryKey: ['market', 'listing', id, locale],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/public/listings/{listing_id}', { params: { path: { listing_id: id }, query: { lang: locale as 'en' } } })),
  });
  const report = useMutation({
    mutationFn: (reason: (typeof REASONS)[number]) => call(auth.client.POST('/v1/listings/{listing_id}/reports', { params: { path: { listing_id: id } }, body: { reason } })),
  });
  const l = listing.data;
  const phone = l?.shop?.contact_phone;
  const chat = l?.shop?.whatsapp_phone;
  const text = { color: th.text };
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      {listing.isPending ? <Loading /> : null}
      {listing.isError ? <RetryBlock error={listing.error} onRetry={() => void listing.refetch()} /> : null}
      {l ? (
        <>
          <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
            {l.photos.map((p) => <Image key={p.id} accessibilityLabel={l.title} source={{ uri: p.variants['w960']?.url ?? Object.values(p.variants)[0]?.url ?? '' }} style={{ width: 280, height: 210, borderRadius: 8 }} />)}
          </ScrollView>
          <Heading>{l.title}</Heading>
          <Text style={{ color: th.text, fontSize: 24, fontWeight: '700' }}>{money(l.price, l.currency)}</Text>
          <Muted>{l.warranty_days ? tt('market.warranty', { days: l.warranty_days }) : tt('market.noWarranty')}</Muted>
          <Button title={tt('tradeIn.upgrade')} variant="secondary" testID="upgrade" onPress={() => push(router, `/trade-ins/new?listing=${l.id}`)} />
          <GradePair listing={l} />
          <ListingCheki listingId={l.id} />
          <ChecksList listing={l} />
          {l.defects ? <View><Heading>{tt('market.defects')}</Heading><Text style={text}>{l.defects}</Text></View> : null}
          {l.parts_replaced ? <View><Heading>{tt('market.partsReplaced')}</Heading><Text style={text}>{l.parts_replaced}</Text></View> : null}
          {l.description ? <View><Heading>{tt('market.about')}</Heading><Text style={text}>{l.description}</Text></View> : null}
          {l.passport_code ? <Button title={tt('market.passport')} variant="secondary" onPress={() => void Linking.openURL(`${WEB}/p/${l.passport_code}`)} /> : null}
          {l.shop ? (
            <View style={{ gap: 8 }}>
              <Heading>{l.shop.name}</Heading>
              <Muted>{[tt(`duka.tier.${l.shop.verification_tier}`), l.shop.area_name].filter(Boolean).join(', ')}</Muted>
              {phone ? <Button title={tt('market.call')} testID="call-shop" onPress={() => void Linking.openURL(`tel:${phone}`)} /> : null}
              {chat ? <Button title={tt('market.whatsapp')} variant="secondary" onPress={() => void Linking.openURL(`https://wa.me/${chat.replace('+', '')}`)} /> : null}
              <Muted>{tt('market.safety')}</Muted>
            </View>
          ) : null}
          {report.isSuccess ? <Banner kind="success">{tt('market.reported')}</Banner> : reporting ? (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {REASONS.map((r) => <Chip key={r} label={tt(`market.reason.${r}`)} testID={`report-${r}`} onPress={() => report.mutate(r)} />)}
            </View>
          ) : <Button title={tt('market.report')} variant="ghost" testID="report" onPress={() => setReporting(true)} />}
          {report.error ? <ErrorBanner error={report.error} /> : null}
        </>
      ) : null}
    </ScrollView>
  );
}
