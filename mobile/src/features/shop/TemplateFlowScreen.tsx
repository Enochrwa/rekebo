import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { cleanAnswers, parseStock, previewTitle, validateAnswers, validatePrices, type Template } from '@/lib/templates';
import { Button, Card, Chip, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { PhotoStrip, type Photo } from './PhotoStrip';

type Lang = 'rw' | 'en' | 'fr';

/**
 * "Photo to listing" without AI: pick a template → answer a few questions → add a photo → set a price.
 * `agent` switches to the field-agent endpoint (the agent lists on behalf of a shop they onboarded).
 */
export function TemplateFlowScreen({ businessId, agent }: { businessId: string; agent?: boolean }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const lang = locale as Lang;
  const templates = useQuery({
    queryKey: ['templates', lang],
    staleTime: 24 * 3600 * 1000,
    queryFn: () => call(auth.client.GET('/v1/catalog/templates', { params: { query: { lang } } })),
  });
  const [tpl, setTpl] = useState<Template | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [min, setMin] = useState('');
  const [max, setMax] = useState('');
  const [stock, setStock] = useState('');
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  if (templates.isPending) return <Loading />;
  if (templates.isError) return <RetryBlock error={templates.error} onRetry={() => void templates.refetch()} />;

  if (!tpl) {
    return (
      <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12 }}>
        <Heading>{t('mobile.template.pick')}</Heading>
        {templates.data.length === 0 ? <EmptyState title={t('mobile.template.none')} /> : null}
        {templates.data.map((x) => (
          <Card key={x.id} onPress={() => setTpl(x)} label={previewTitle(x.title_pattern, {}) || x.slug} testID={`tpl-${x.slug}`}>
            <Text style={{ color: th.text, fontWeight: '600' }}>{x.category.name}</Text>
            <Muted>{x.title_pattern.replace(/\{(\w+)\}/g, '…')}</Muted>
          </Card>
        ))}
      </ScrollView>
    );
  }

  const goods = tpl.type !== 'service';
  const title = previewTitle(tpl.title_pattern, answers);

  async function submit() {
    if (!tpl) return;
    const found: Record<string, string> = {};
    const a = validateAnswers(tpl.fields, answers);
    for (const [k, v] of Object.entries(a)) found[k] = t(`mobile.errors.fields.${v === 'required' ? 'required' : v === 'invalid_option' ? 'invalidOption' : 'tooLong'}`);
    const prices = validatePrices(min, max);
    if (prices.problems.price_min) found['price_min'] = t(`mobile.errors.fields.price_${prices.problems.price_min}`);
    if (prices.problems.price_max) found['price_max'] = t(`mobile.errors.fields.price_${prices.problems.price_max}`);
    const stockN = goods ? parseStock(stock) : null;
    if (Number.isNaN(stockN)) found['stock'] = t('mobile.errors.fields.stockNumber');
    setProblems(found);
    if (Object.keys(found).length) return;
    setSaving(true);
    setFailure(null);
    try {
      const body = {
        template_id: tpl.id,
        answers: cleanAnswers(tpl.fields, answers),
        price_min: prices.price_min,
        price_max: prices.price_max,
        photo_media_ids: photos.map((p) => p.id),
        lang,
        status: 'active' as const,
        ...(goods && stockN !== null ? { stock: stockN as number } : {}),
      };
      const path = { business_id: businessId };
      if (agent) await call(auth.client.POST('/v1/agent/businesses/{business_id}/items/from-template', { params: { path, query: { lang } }, body }));
      else await call(auth.client.POST('/v1/businesses/{business_id}/items/from-template', { params: { path, query: { lang } }, body }));
      await qc.invalidateQueries({ queryKey: ['items', businessId] });
      router.back();
    } catch (e) {
      setFailure(e);
    } finally {
      setSaving(false);
    }
  }

  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Button title={t('mobile.template.change')} variant="ghost" onPress={() => { setTpl(null); setAnswers({}); }} />
      <Heading>{tpl.category.name}</Heading>
      {tpl.fields.map((f) =>
        f.kind === 'select' && f.options?.length ? (
          <View key={f.key} style={{ gap: 8 }}>
            <Text style={{ color: th.text, fontWeight: '600' }}>{f.label}{f.required ? ' *' : ''}</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {f.options.map((o) => <Chip key={o} label={o} selected={answers[f.key] === o} onPress={() => setAnswers((p) => ({ ...p, [f.key]: o }))} testID={`opt-${f.key}-${o}`} />)}
            </View>
            {problems[f.key] ? <Text accessibilityRole="alert" style={{ color: th.danger }}>{problems[f.key]}</Text> : null}
          </View>
        ) : (
          <TextField key={f.key} label={`${f.label}${f.required ? ' *' : ''}`} value={answers[f.key] ?? ''} maxLength={60} onChangeText={(v) => setAnswers((p) => ({ ...p, [f.key]: v }))} error={problems[f.key] ?? null} testID={`field-${f.key}`} />
        ),
      )}
      <Card><Muted>{t('mobile.template.preview')}</Muted><Text style={{ color: th.text, fontWeight: '700' }} testID="title-preview">{title || '—'}</Text></Card>
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="shop_photo" max={5} label={t('mobile.item.photos')} />
      <TextField label={t('mobile.item.priceMin')} hint={t('mobile.item.priceHint')} value={min} onChangeText={setMin} keyboardType="number-pad" error={problems['price_min'] ?? null} testID="tpl-min" />
      <TextField label={t('mobile.item.priceMax')} value={max} onChangeText={setMax} keyboardType="number-pad" error={problems['price_max'] ?? null} testID="tpl-max" />
      {goods ? <TextField label={t('mobile.item.stock')} value={stock} onChangeText={setStock} keyboardType="number-pad" error={problems['stock'] ?? null} /> : null}
      {failure ? <ErrorBanner error={failure} /> : null}
      <Button title={t('mobile.template.publish')} loading={saving} onPress={() => void submit()} testID="tpl-submit" />
    </ScrollView>
  );
}
