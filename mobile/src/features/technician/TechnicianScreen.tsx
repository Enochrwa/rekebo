import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, TextField, useTheme } from '@/ui';
import { leafCategories, useCategories } from '../find/queries';

type Mine = components['schemas']['MyPassportOut'];
const KINDS = ['certificate', 'training', 'apprenticeship', 'award'] as const;
const LANGS = ['rw', 'en', 'fr', 'sw'] as const;
const KEY = ['me', 'technician'];
const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

export function TechnicianScreen() {
  const auth = useAuthManager();
  const { locale } = useI18n();
  const q = useQuery({ queryKey: [...KEY, locale], queryFn: () => call(auth.client.GET('/v1/me/technician-profile', { params: { query: { lang: locale } } })) });
  if (q.isPending) return <Loading />;
  if (q.isError) return <ScrollView contentContainerStyle={{ padding: 16 }}><RetryBlock error={q.error} hasCache={false} onRetry={() => void q.refetch()} /></ScrollView>;
  return <Editor key={q.data.profile?.id ?? 'new'} mine={q.data} />;
}

function Editor({ mine }: { mine: Mine }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const cats = useCategories();
  const p = mine.profile;
  const [name, setName] = useState(p?.display_name ?? '');
  const [headline, setHeadline] = useState(p?.headline ?? '');
  const [bio, setBio] = useState(p?.bio ?? '');
  const [year, setYear] = useState(p?.started_year ? String(p.started_year) : '');
  const [skills, setSkills] = useState<string[]>(p?.skill_category_ids ?? []);
  const [langs, setLangs] = useState<string[]>(p?.languages ?? []);
  const [pub, setPub] = useState(p?.visibility === 'public');
  const [shops, setShops] = useState(p?.show_shops ?? false);
  const [kind, setKind] = useState<(typeof KINDS)[number]>('certificate');
  const [title, setTitle] = useState('');
  const [issuer, setIssuer] = useState('');
  const refresh = () => qc.invalidateQueries({ queryKey: KEY });
  const save = useMutation({
    mutationFn: () => call(auth.client.PUT('/v1/me/technician-profile', { body: { display_name: name.trim(), headline: headline.trim() || null, bio: bio.trim() || null, skill_category_ids: skills, languages: langs as never, started_year: year ? Number(year) : null, visibility: pub ? 'public' : 'hidden', show_shops: shops } })),
    onSuccess: refresh,
  });
  const add = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/technician-profile/credentials', { body: { kind, title: title.trim(), issuer: issuer.trim() || null } })),
    onSuccess: () => { setTitle(''); setIssuer(''); return refresh(); },
  });
  const drop = useMutation({
    mutationFn: async (id: string) => { await auth.client.DELETE('/v1/me/technician-profile/credentials/{credential_id}', { params: { path: { credential_id: id } } }); },
    onSuccess: refresh,
  });
  const err = [save.error, add.error, drop.error].find(Boolean);
  const jobs = mine.preview?.jobs;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('technician.title')}</Heading>
      <Muted>{t('technician.intro')}</Muted>
      <TextField label={t('technician.name')} value={name} onChangeText={setName} maxLength={80} testID="tech-name" />
      <TextField label={t('technician.headline')} value={headline} onChangeText={setHeadline} maxLength={120} />
      <TextField label={t('technician.bio')} value={bio} onChangeText={setBio} multiline maxLength={600} />
      <TextField label={t('technician.since')} value={year} onChangeText={(v) => setYear(v.replace(/\D/g, '').slice(0, 4))} keyboardType="number-pad" />
      <Text accessibilityRole="header">{t('technician.skills')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {leafCategories(cats.data ?? []).map((c) => <Chip key={c.id} label={c.name} selected={skills.includes(c.id)} onPress={() => setSkills(toggle(skills, c.id))} />)}
      </View>
      <Text accessibilityRole="header">{t('technician.languages')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{LANGS.map((l) => <Chip key={l} label={l.toUpperCase()} selected={langs.includes(l)} onPress={() => setLangs(toggle(langs, l))} />)}</View>
      <SwitchRow label={t('technician.public')} value={pub} onValueChange={setPub} />
      <SwitchRow label={t('technician.showShops')} value={shops} onValueChange={setShops} />
      <Button title={t('technician.save')} disabled={name.trim().length < 2} loading={save.isPending} onPress={() => save.mutate()} testID="tech-save" />
      {p ? (
        <>
          <Text accessibilityRole="header" style={{ fontWeight: '700', color: th.text }}>{t('technician.credentials.title')}</Text>
          <Muted>{t('technician.credentials.hint')}</Muted>
          {p.credentials.map((c) => (
            <Card key={c.id}>
              <Text style={{ fontWeight: '700', color: th.text }}>{`${c.title}${c.issuer ? ` · ${c.issuer}` : ''}`}</Text>
              <Muted>{t(`technician.credentials.status.${c.status}`)}</Muted>
              <Button title={t('technician.credentials.remove')} variant="secondary" onPress={() => drop.mutate(c.id)} />
            </Card>
          ))}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{KINDS.map((k) => <Chip key={k} label={t(`technician.credentials.kinds.${k}`)} selected={kind === k} onPress={() => setKind(k)} />)}</View>
          <TextField label={t('technician.credentials.name')} value={title} onChangeText={setTitle} maxLength={120} />
          <TextField label={t('technician.credentials.issuer')} value={issuer} onChangeText={setIssuer} maxLength={120} />
          <Button title={t('technician.credentials.add')} variant="secondary" disabled={title.trim().length < 2} loading={add.isPending} onPress={() => add.mutate()} />
          <Text accessibilityRole="header" style={{ fontWeight: '700', color: th.text }}>{t('technician.share.title')}</Text>
          {p.visibility === 'public' ? (
            <Button title={t('technician.share.whatsapp')} onPress={() => void Share.share({ message: t('technician.share.text', { url: p.public_url }) })} testID="tech-share" />
          ) : <Muted>{t('technician.share.hidden')}</Muted>}
          {jobs ? (
            <Card>
              <Text style={{ fontWeight: '700', color: th.text }}>{t('technician.public.jobs')}</Text>
              <Muted>{jobs.total === 0 ? t('technician.public.noJobs') : t('technician.public.jobsLine', { total: jobs.total, confirmed: jobs.confirmed, shops: jobs.shops })}</Muted>
            </Card>
          ) : null}
        </>
      ) : null}
      {err ? <ErrorBanner error={err} /> : null}
    </ScrollView>
  );
}
