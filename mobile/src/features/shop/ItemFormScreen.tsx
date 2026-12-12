import { useQuery, useQueryClient } from '@tanstack/react-query';
import type { components } from '@rekebo/api-client';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { parseStock, validatePrices } from '@/lib/templates';
import { Button, Chip, ErrorBanner, Loading, RetryBlock, TextField, useTheme } from '@/ui';
import { leafCategories, useCategories } from '../find/queries';
import { PhotoStrip, type Photo } from './PhotoStrip';

type Lang = 'rw' | 'en' | 'fr';
const TYPES = ['service', 'product', 'part', 'device'] as const;
const GRADES = ['new', 'like_new', 'good', 'fair', 'for_parts'] as const;
type Type = (typeof TYPES)[number];
type Grade = (typeof GRADES)[number];

/** Create (no `itemId`) or edit one catalogue item. */
export function ItemFormScreen({ businessId, itemId }: { businessId: string; itemId?: string }) {
  const { locale } = useI18n();
  const auth = useAuthManager();
  const lang = locale as Lang;
  const existing = useQuery({
    queryKey: ['item', businessId, itemId, lang],
    enabled: !!itemId,
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/items/{item_id}', { params: { path: { business_id: businessId, item_id: itemId! }, query: { lang } } })),
  });
  if (itemId && existing.isPending) return <Loading />;
  if (itemId && existing.isError) return <RetryBlock error={existing.error} onRetry={() => void existing.refetch()} />;
  return <ItemForm businessId={businessId} {...(itemId ? { itemId } : {})} {...(existing.data ? { initial: existing.data } : {})} />;
}

type Existing = components['schemas']['ItemOut'];

function ItemForm({ businessId, itemId, initial }: { businessId: string; itemId?: string; initial?: Existing }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const lang = locale as Lang;
  const cats = useCategories();
  const [type, setType] = useState<Type>(initial?.type ?? 'service');
  const [categoryId, setCategoryId] = useState<string | null>(initial?.category.id ?? null);
  const [title, setTitle] = useState(initial?.title ?? '');
  const [description, setDescription] = useState(initial?.description ?? '');
  const [min, setMin] = useState(initial?.price_min == null ? '' : String(initial.price_min));
  const [max, setMax] = useState(initial?.price_max == null ? '' : String(initial.price_max));
  const [grade, setGrade] = useState<Grade | null>((initial?.grade as Grade | null | undefined) ?? null);
  const [stock, setStock] = useState(initial?.stock == null ? '' : String(initial.stock));
  const [status, setStatus] = useState<'draft' | 'active'>(initial?.status === 'draft' ? 'draft' : 'active');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  const goods = type !== 'service';

  async function save() {
    const e: Record<string, string> = {};
    if (title.trim().length < 3) e['title'] = t('mobile.item.titleShort');
    if (!categoryId) e['category'] = t('mobile.item.categoryRequired');
    const prices = validatePrices(min, max);
    if (prices.problems.price_min) e['min'] = t(`mobile.errors.fields.price_${prices.problems.price_min}`);
    if (prices.problems.price_max) e['max'] = t(`mobile.errors.fields.price_${prices.problems.price_max}`);
    const stockN = goods ? parseStock(stock) : null;
    if (Number.isNaN(stockN)) e['stock'] = t('mobile.errors.fields.stockNumber');
    setErrors(e);
    if (Object.keys(e).length) return;
    setSaving(true);
    setFailure(null);
    try {
      const common = {
        title: title.trim(),
        description: description.trim() || null,
        price_min: prices.price_min,
        price_max: prices.price_max,
        grade: goods ? grade : null,
        stock: goods ? (stockN as number | null) : null,
      };
      const path = { business_id: businessId };
      if (itemId) {
        await call(auth.client.PATCH('/v1/businesses/{business_id}/items/{item_id}', {
          params: { path: { ...path, item_id: itemId }, query: { lang } },
          body: { ...common, category_id: categoryId, status },
        }));
      } else {
        await call(auth.client.POST('/v1/businesses/{business_id}/items', {
          params: { path, query: { lang } },
          body: { ...common, type, category_id: categoryId!, status, lang, photo_media_ids: photos.map((p) => p.id) },
        }));
      }
      await qc.invalidateQueries({ queryKey: ['items', businessId] });
      router.back();
    } catch (err) {
      setFailure(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      {!itemId ? (
        <>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.item.type')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {TYPES.map((x) => <Chip key={x} label={t(`mobile.itemType.${x}`)} selected={type === x} onPress={() => setType(x)} />)}
          </View>
        </>
      ) : null}
      <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.item.category')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {leafCategories(cats.data).map((c) => <Chip key={c.id} label={c.name} selected={categoryId === c.id} onPress={() => setCategoryId(c.id)} />)}
      </View>
      {errors['category'] ? <Text accessibilityRole="alert" style={{ color: th.danger }}>{errors['category']}</Text> : null}
      <TextField label={t('mobile.item.title')} value={title} onChangeText={setTitle} maxLength={120} error={errors['title'] ?? null} testID="item-title" />
      <TextField label={t('mobile.item.description')} value={description} onChangeText={setDescription} multiline maxLength={600} />
      <TextField label={t('mobile.item.priceMin')} hint={t('mobile.item.priceHint')} value={min} onChangeText={setMin} keyboardType="number-pad" error={errors['min'] ?? null} testID="item-min" />
      <TextField label={t('mobile.item.priceMax')} value={max} onChangeText={setMax} keyboardType="number-pad" error={errors['max'] ?? null} testID="item-max" />
      {goods ? (
        <>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.item.grade')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            <Chip label={t('mobile.item.gradeNone')} selected={!grade} onPress={() => setGrade(null)} />
            {GRADES.map((g) => <Chip key={g} label={t(`mobile.grade.${g}`)} selected={grade === g} onPress={() => setGrade(g)} />)}
          </View>
          <TextField label={t('mobile.item.stock')} hint={t('mobile.item.stockHint')} value={stock} onChangeText={setStock} keyboardType="number-pad" error={errors['stock'] ?? null} />
        </>
      ) : null}
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Chip label={t('mobile.status.active')} selected={status === 'active'} onPress={() => setStatus('active')} />
        <Chip label={t('mobile.status.draft')} selected={status === 'draft'} onPress={() => setStatus('draft')} />
      </View>
      {!itemId ? <PhotoStrip photos={photos} onChange={setPhotos} purpose="item_photo" max={5} label={t('mobile.item.photos')} /> : null}
      {failure ? <ErrorBanner error={failure} /> : null}
      <Button title={t('mobile.item.save')} loading={saving} onPress={() => void save()} testID="item-save" />
    </ScrollView>
  );
}
