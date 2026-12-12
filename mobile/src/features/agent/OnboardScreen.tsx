import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { getPosition } from '@/lib/device';
import { useI18n } from '@/lib/i18n';
import { replace } from '@/lib/nav';
import type { Coords } from '@/lib/search';
import { slugify } from '@/lib/templates';
import { Banner, Button, Chip, ErrorBanner, Muted, TextField, useTheme } from '@/ui';
import { leafCategories, useCategories, useDistricts } from '../find/queries';

export function OnboardScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const districts = useDistricts();
  const cats = useCategories();
  const [name, setName] = useState('');
  const [slug, setSlug] = useState('');
  const [slugTouched, setSlugTouched] = useState(false);
  const [districtId, setDistrictId] = useState<string | null>(null);
  const [categoryIds, setCategoryIds] = useState<string[]>([]);
  const [address, setAddress] = useState('');
  const [shopPhone, setShopPhone] = useState('');
  const [ownerPhone, setOwnerPhone] = useState('');
  const [pin, setPin] = useState<Coords | null>(null);
  const [pinState, setPinState] = useState<'idle' | 'busy' | 'denied' | 'unavailable'>('idle');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  const effectiveSlug = slugTouched ? slug : slugify(name);
  const toggleCat = (id: string) => setCategoryIds((c) => (c.includes(id) ? c.filter((x) => x !== id) : c.length < 8 ? [...c, id] : c));

  async function capturePin() {
    setPinState('busy');
    const r = await getPosition();
    if (r.ok) { setPin(r.coords); setPinState('idle'); } else setPinState(r.reason);
  }

  async function submit() {
    const e: Record<string, string> = {};
    if (name.trim().length < 2) e['name'] = t('mobile.agent.errName');
    if (effectiveSlug.length < 3) e['slug'] = t('mobile.errors.fields.slug');
    if (!districtId) e['district'] = t('mobile.agent.errDistrict');
    if (categoryIds.length === 0) e['categories'] = t('mobile.agent.errCategories');
    if (ownerPhone.replace(/\D/g, '').length < 9) e['owner'] = t('mobile.errors.fields.phoneInvalid');
    setErrors(e);
    if (Object.keys(e).length) return;
    setSaving(true);
    setFailure(null);
    try {
      const out = await call(auth.client.POST('/v1/agent/onboard-business', {
        body: {
          owner_phone: ownerPhone.trim(),
          business: {
            name: name.trim(),
            slug: effectiveSlug,
            admin_area_id: districtId!,
            category_ids: categoryIds,
            address_hint: address.trim() || null,
            contact_phone: shopPhone.trim() || null,
            location: pin,
            lang: locale,
          },
        },
      }));
      await qc.invalidateQueries({ queryKey: ['agent-shops'] });
      replace(router, `/agent/${out.business_id}`);
    } catch (err) {
      setFailure(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <TextField label={t('mobile.agent.shopName')} value={name} onChangeText={setName} maxLength={80} error={errors['name'] ?? null} testID="ob-name" />
      <TextField label={t('mobile.agent.slug')} hint={t('mobile.agent.slugHint')} value={effectiveSlug} autoCapitalize="none" autoCorrect={false} maxLength={32} onChangeText={(v) => { setSlugTouched(true); setSlug(v.toLowerCase()); }} error={errors['slug'] ?? null} />
      <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.find.district')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {(districts.data ?? []).map((d) => <Chip key={d.id} label={d.name} selected={districtId === d.id} onPress={() => setDistrictId(d.id)} />)}
      </View>
      {errors['district'] ? <Text accessibilityRole="alert" style={{ color: th.danger }}>{errors['district']}</Text> : null}
      <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.find.category')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {leafCategories(cats.data).map((c) => <Chip key={c.id} label={c.name} selected={categoryIds.includes(c.id)} onPress={() => toggleCat(c.id)} />)}
      </View>
      {errors['categories'] ? <Text accessibilityRole="alert" style={{ color: th.danger }}>{errors['categories']}</Text> : null}
      <TextField label={t('mobile.agent.landmark')} value={address} onChangeText={setAddress} maxLength={160} />
      <TextField label={t('mobile.agent.shopPhone')} value={shopPhone} onChangeText={setShopPhone} keyboardType="phone-pad" maxLength={32} />
      <View style={{ gap: 8 }}>
        <Button title={pin ? t('mobile.agent.pinSet') : t('mobile.agent.pinCapture')} variant="secondary" loading={pinState === 'busy'} onPress={() => void capturePin()} testID="ob-pin" />
        {pin ? <Muted>{pin.lat.toFixed(5)}, {pin.lng.toFixed(5)}</Muted> : <Muted>{t('mobile.agent.pinHelp')}</Muted>}
        {pinState === 'denied' ? <Banner>{t('mobile.find.locationDenied')}</Banner> : null}
        {pinState === 'unavailable' ? <Banner>{t('mobile.find.locationUnavailable')}</Banner> : null}
      </View>
      <TextField label={t('mobile.agent.ownerPhone')} hint={t('mobile.agent.ownerPhoneHint')} value={ownerPhone} onChangeText={setOwnerPhone} keyboardType="phone-pad" maxLength={32} error={errors['owner'] ?? null} testID="ob-owner" />
      {failure ? <ErrorBanner error={failure} /> : null}
      <Button title={t('mobile.agent.create')} loading={saving} onPress={() => void submit()} testID="ob-submit" />
    </ScrollView>
  );
}
