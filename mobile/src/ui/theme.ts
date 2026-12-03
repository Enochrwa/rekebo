import { useColorScheme } from 'react-native';
import { color, touchTarget } from '@rekebo/design-tokens';

export function useTheme() {
  const dark = useColorScheme() === 'dark';
  return {
    dark,
    surface: dark ? color.gray[900] : color.gray[0],
    text: dark ? color.gray[50] : color.gray[900],
    textMuted: dark ? color.gray[300] : color.gray[600],
    primary: dark ? color.teal[300] : color.teal[600],
    border: dark ? color.gray[700] : color.gray[200],
    card: dark ? color.gray[800] : color.gray[50],
    onPrimary: color.gray[0],
    danger: color.danger,
    success: color.success,
    disabled: color.gray[300],
    touchTarget,
  };
}
