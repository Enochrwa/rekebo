import { useId, type ReactNode } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Switch, Text, TextInput, View, type TextInputProps } from 'react-native';
import { radius, space } from '@rekebo/design-tokens';
import { relief, useTheme } from './theme';

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost';

export function Button({
  title, onPress, variant = 'primary', loading, disabled, testID,
}: { title: string; onPress: () => void; variant?: Variant; loading?: boolean; disabled?: boolean; testID?: string }) {
  const th = useTheme();
  const off = disabled || loading;
  const bg = off ? th.disabled : variant === 'primary' ? th.fill : variant === 'danger' ? th.danger : 'transparent';
  const fg = variant === 'primary' || variant === 'danger' ? th.onPrimary : th.primary;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!off, busy: !!loading }}
      accessibilityLabel={title}
      disabled={off}
      onPress={onPress}
      testID={testID}
      style={({ pressed }) => [
        styles.button,
        { backgroundColor: bg, borderColor: variant === 'secondary' ? th.text : 'transparent', borderBottomColor: variant === 'secondary' ? th.text : th.thread, opacity: pressed ? 0.85 : 1, minHeight: th.touchTarget },
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[styles.buttonText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export function TextField({
  label, hint, error, ...input
}: TextInputProps & { label: string; hint?: string; error?: string | null }) {
  const th = useTheme();
  const id = useId();
  return (
    <View style={{ gap: space[1] }}>
      <Text nativeID={id} style={[styles.label, { color: th.text }]}>{label}</Text>
      <TextInput
        {...input}
        accessibilityLabelledBy={id}
        accessibilityLabel={label}
        placeholderTextColor={th.textMuted}
        style={[styles.input, { color: th.text, borderColor: error ? th.danger : th.border, minHeight: th.touchTarget }, input.style]}
      />
      {error ? <Text accessibilityRole="alert" style={{ color: th.danger, fontSize: 14 }}>{error}</Text> : hint ? <Text style={{ color: th.textMuted, fontSize: 14 }}>{hint}</Text> : null}
    </View>
  );
}

export function SwitchRow({
  label, description, value, onValueChange, disabled,
}: { label: string; description?: string; value: boolean; onValueChange: (v: boolean) => void; disabled?: boolean }) {
  const th = useTheme();
  return (
    <View style={[styles.row, { minHeight: th.touchTarget }]}>
      <View style={{ flex: 1 }}>
        <Text style={{ color: th.text, fontSize: 16 }}>{label}</Text>
        {description ? <Text style={{ color: th.textMuted, fontSize: 14 }}>{description}</Text> : null}
      </View>
      <Switch accessibilityLabel={label} value={value} onValueChange={onValueChange} disabled={disabled} trackColor={{ true: th.fill }} />
    </View>
  );
}

export function Banner({ kind = 'info', children }: { kind?: 'error' | 'success' | 'info'; children: ReactNode }) {
  const th = useTheme();
  const c = kind === 'error' ? th.danger : kind === 'success' ? th.success : th.primary;
  return (
    <View accessibilityRole={kind === 'error' ? 'alert' : undefined} style={[styles.banner, { borderColor: c }]}>
      <Text style={{ color: c, fontSize: 14 }}>{children}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  button: { ...relief, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space[4] },
  buttonText: { fontSize: 16, fontWeight: '600' },
  label: { fontSize: 14, fontWeight: '500' },
  input: { borderWidth: 1, borderRadius: radius.md, paddingHorizontal: space[3], fontSize: 16 },
  row: { flexDirection: 'row', alignItems: 'center', gap: space[3] },
  banner: { borderWidth: 1, borderRadius: radius.md, padding: space[3] },
});
