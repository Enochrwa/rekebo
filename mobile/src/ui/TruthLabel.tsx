import { StyleSheet, Text, View } from 'react-native';
import { radius, space, truthLabel } from '@rekebo/design-tokens';

export type TruthKind = keyof typeof truthLabel;

/** Shows HOW we know a value (Measured / Inspected / Reported / Manufacturer / Estimated). */
export function TruthLabel({ kind, label }: { kind: TruthKind; label: string }) {
  const c = truthLabel[kind];
  return (
    <View style={[styles.pill, { backgroundColor: c.bg }]} accessibilityLabel={label}>
      <Text style={[styles.text, { color: c.fg }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: { alignSelf: 'flex-start', borderRadius: radius.full, paddingHorizontal: space[2], paddingVertical: space[1] },
  text: { fontSize: 12, fontWeight: '600' },
});
