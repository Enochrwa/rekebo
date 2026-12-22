import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { emptyForm, toBody, toForm, type ProfileForm } from '@rekebo/validators';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, ErrorBanner, Muted, TextField, useTheme } from '@/ui';

/** Platform roles that hold `models.curate`. Only hides controls: the API is the authority. */
export const canCurate = (roles: readonly string[] | undefined): boolean =>
  !!roles?.some((r) => r === 'admin' || r === 'moderator');

type Lang = 'rw' | 'en' | 'fr';
type Node = { id: string; name: string; kind: string; children?: Node[] };
const deviceKinds = (nodes: Node[]): Node[] =>
  nodes.flatMap((n) => [...(n.kind === 'device' && !n.children?.length ? [n] : []), ...deviceKinds(n.children ?? [])]);

export function CurationScreen() {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const [q, setQ] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ['admin-models', q],
    queryFn: () => call(auth.client.GET('/v1/admin/device-models', { params: { query: { lang: locale as Lang, ...(q ? { q } : {}) } } })),
  });
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 24, gap: 12, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Text accessibilityRole="header" style={{ color: th.text, fontSize: 22, fontWeight: '700' }}>{t('care.admin.title')}</Text>
      <Muted>{t('care.admin.intro')}</Muted>
      <TextField label={t('care.admin.search')} value={q} onChangeText={setQ} maxLength={40} />
      {list.error ? <ErrorBanner error={list.error} /> : null}
      {(Array.isArray(list.data) ? list.data : []).map((m) => (
        <View key={m.model_id} style={{ gap: 8 }}>
          <Card label={`${m.brand} ${m.name}`} onPress={() => setOpen(open === m.model_id ? null : m.model_id)} testID={`model-${m.model_id}`}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{`${m.brand} ${m.name}`}</Text>
            <Muted>{`${m.category} · ${tt(`care.admin.status.${m.status}`)}`}</Muted>
          </Card>
          {open === m.model_id ? <Editor modelId={m.model_id} initial={m.profile ? toForm(m.profile) : emptyForm()} onSaved={() => setOpen(null)} /> : null}
        </View>
      ))}
      <AddModel />
    </ScrollView>
  );
}

function Editor({ modelId, initial, onSaved }: { modelId: string; initial: ProfileForm; onSaved: () => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [f, setF] = useState<ProfileForm>(initial);
  const set = (p: Partial<ProfileForm>) => setF((x) => ({ ...x, ...p }));
  const save = useMutation({
    mutationFn: (status: 'draft' | 'published') =>
      call(auth.client.PUT('/v1/admin/device-models/{model_id}/profile', { params: { path: { model_id: modelId } }, body: toBody(f, status) })),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['admin-models'] }); onSaved(); },
  });
  const areas = [['specs', 'care.admin.specs'], ['strengths', 'care.admin.strengths'], ['limits', 'care.admin.limits'], ['common_issues', 'care.admin.issues'], ['care_tips', 'care.admin.care']] as const;
  return (
    <View style={{ gap: 10 }}>
      <Muted>{t('care.admin.truth')}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {(['estimated', 'reported', 'manufacturer'] as const).map((k) => <Chip key={k} label={tt(`truth.${k}`)} selected={f.truth_label === k} onPress={() => set({ truth_label: k })} />)}
      </View>
      <TextField label={t('care.admin.source')} value={f.source_note} onChangeText={(source_note) => set({ source_note })} maxLength={200} />
      <TextField label={t('care.admin.year')} value={f.release_year} onChangeText={(v) => set({ release_year: v.replace(/\D/g, '') })} keyboardType="number-pad" maxLength={4} />
      <TextField label={`${t('care.admin.support')} (YYYY-MM-DD)`} value={f.support_until} onChangeText={(support_until) => set({ support_until })} maxLength={10} />
      <Muted>{t('care.admin.lines')}</Muted>
      {areas.map(([key, label]) => <TextField key={key} label={t(label)} value={f[key]} onChangeText={(v) => set({ [key]: v })} multiline />)}
      {save.error ? <ErrorBanner error={save.error} /> : null}
      <Button variant="secondary" title={t('care.admin.saveDraft')} loading={save.isPending} onPress={() => save.mutate('draft')} testID="save-draft" />
      <Button title={t('care.admin.publish')} loading={save.isPending} onPress={() => save.mutate('published')} testID="publish" />
    </View>
  );
}

function AddModel() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [category, setCategory] = useState('');
  const [brand, setBrand] = useState('');
  const [name, setName] = useState('');
  const categories = useQuery({ queryKey: ['categories', locale], queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang: locale as Lang } } })) });
  const add = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/admin/device-models', { body: { category_id: category, brand, name } })),
    onSuccess: () => { setBrand(''); setName(''); return qc.invalidateQueries({ queryKey: ['admin-models'] }); },
  });
  return (
    <View style={{ gap: 10, marginTop: 16 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontSize: 18, fontWeight: '700' }}>{t('care.admin.add')}</Text>
      <Muted>{t('care.admin.category')}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {deviceKinds(Array.isArray(categories.data) ? categories.data : []).map((c) => <Chip key={c.id} label={c.name} selected={category === c.id} onPress={() => setCategory(c.id)} />)}
      </View>
      <TextField label={t('care.admin.brand')} value={brand} onChangeText={setBrand} maxLength={40} />
      <TextField label={t('care.admin.model')} value={name} onChangeText={setName} maxLength={60} />
      {add.error ? <ErrorBanner error={add.error} /> : null}
      <Button variant="secondary" title={t('care.admin.add')} disabled={!category || !brand.trim() || !name.trim()} loading={add.isPending} onPress={() => add.mutate()} testID="add-model" />
    </View>
  );
}
