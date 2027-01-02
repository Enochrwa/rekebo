import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Chip, Muted, TextField } from '@/ui';
import type { Lang } from './FeedScreen';
import { flatten } from './FollowingScreen';

export type Tags = { categoryId: string | null; model: { id: string; name: string } | null };

/** Optional category and device model, so people who follow either one see the item. */
export function TagPicker({ value, onChange }: { value: Tags; onChange: (v: Tags) => void }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const lang = locale as Lang;
  const [query, setQuery] = useState('');
  const categories = useQuery({ queryKey: ['categories', lang], staleTime: 3_600_000, queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang } } })) });
  const models = useQuery({ queryKey: ['device-models'], staleTime: 3_600_000, queryFn: () => call(auth.client.GET('/v1/device-models')) });
  const wanted = query.trim().toLowerCase();
  const matches = wanted.length < 2 ? [] : (models.data ?? []).filter((m) => `${m.brand} ${m.name}`.toLowerCase().includes(wanted)).slice(0, 6);
  return (
    <View style={{ gap: 8 }}>
      <Muted>{t('social.posts.category')}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {flatten(categories.data ?? []).map((c) => (
          <Chip key={c.id} label={c.name} selected={value.categoryId === c.id} testID={`tag-category-${c.id}`} onPress={() => onChange({ ...value, categoryId: value.categoryId === c.id ? null : c.id })} />
        ))}
      </View>
      {value.model ? (
        <Chip label={`${value.model.name} ✕`} selected testID="tag-model-clear" onPress={() => onChange({ ...value, model: null })} />
      ) : (
        <>
          <TextField label={t('social.posts.model')} value={query} onChangeText={setQuery} testID="tag-model-search" />
          {matches.map((m) => (
            <Button key={m.id} variant="secondary" title={`${m.brand} ${m.name}`} testID={`tag-model-${m.id}`} onPress={() => { setQuery(''); onChange({ ...value, model: { id: m.id, name: `${m.brand} ${m.name}` } }); }} />
          ))}
        </>
      )}
    </View>
  );
}
