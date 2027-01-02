import { Image, Text, View } from 'react-native';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/ui';

interface Photo { url: string }

/** Before and after, side by side, each named on the picture. */
export function Pair({ before, after }: { before: Photo; after: Photo }) {
  const { t } = useI18n();
  const th = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: 10 }}>
      {([[before, t('community.before')], [after, t('community.after')]] as const).map(([photo, name]) => (
        <View key={name} style={{ flex: 1 }}>
          <Image source={{ uri: photo.url }} accessibilityLabel={name} style={{ width: '100%', aspectRatio: 3 / 4, borderRadius: 14, backgroundColor: th.muted }} />
          <Text style={{ position: 'absolute', left: 0, bottom: 0, backgroundColor: th.card, color: th.text, paddingHorizontal: 10, paddingVertical: 4, fontWeight: '600' }}>{name}</Text>
        </View>
      ))}
      <View pointerEvents="none" style={{ position: 'absolute', top: 6, bottom: 6, left: '50%', marginLeft: -2, justifyContent: 'space-between' }}>
        {Array.from({ length: 9 }, (_, i) => <View key={i} style={{ width: 4, height: 10, borderRadius: 2, backgroundColor: th.thread }} />)}
      </View>
    </View>
  );
}
