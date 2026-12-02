import { locales, messages } from '@rekebo/i18n';
import { SafeAreaView, StyleSheet, Text, View } from 'react-native';
import { deviceLocale } from '@/lib/locale';
import { TruthLabel, useTheme } from '@/ui';

export default function Home() {
  const theme = useTheme();
  const locale = deviceLocale();
  const m = messages[locale];
  return (
    <SafeAreaView style={[styles.root, { backgroundColor: theme.surface }]}>
      <View style={styles.body}>
        <Text style={[styles.title, { color: theme.primary }]}>{m.app.name}</Text>
        <Text style={[styles.tagline, { color: theme.text }]}>{m.app.tagline}</Text>
        {locales.map((l) => (
          <Text key={l} style={{ color: theme.textMuted }}>
            {l}: {messages[l].common.hello}
          </Text>
        ))}
        <TruthLabel kind="estimated" label={m.truth.estimated} />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  body: { flex: 1, justifyContent: 'center', padding: 24, gap: 12 },
  title: { fontSize: 36, fontWeight: '700' },
  tagline: { fontSize: 18 },
});
