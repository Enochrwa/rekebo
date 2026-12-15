import QRCode from 'qrcode';
import { useMemo } from 'react';
import { View } from 'react-native';

/** Light margin the QR standard asks for, in modules. */
const QUIET = 4;

/** Runs of equal colour per row, so one row costs a handful of views instead of one per module. */
export function qrRows(value: string): { size: number; rows: { dark: boolean; length: number }[][] } {
  const { size, data } = QRCode.create(value, { errorCorrectionLevel: 'M' }).modules;
  const rows = Array.from({ length: size }, (_, y) => {
    const runs: { dark: boolean; length: number }[] = [];
    for (let x = 0; x < size; x += 1) {
      const dark = !!data[y * size + x];
      const last = runs[runs.length - 1];
      if (last && last.dark === dark) last.length += 1;
      else runs.push({ dark, length: 1 });
    }
    return runs;
  });
  return { size, rows };
}

/** Drawn with plain views (no native module). Always black on white so cameras read it in dark mode too. */
export function QrCode({ value, label, width = 264 }: { value: string; label: string; width?: number }) {
  const { size, rows } = useMemo(() => qrRows(value), [value]);
  const cell = Math.max(2, Math.floor(width / (size + QUIET * 2)));
  return (
    <View accessible accessibilityRole="image" accessibilityLabel={label} testID="qr-code" style={{ alignSelf: 'center', backgroundColor: '#fff', padding: cell * QUIET }}>
      {rows.map((runs, y) => (
        <View key={y} style={{ flexDirection: 'row' }}>
          {runs.map((r, i) => <View key={i} style={{ width: r.length * cell, height: cell, backgroundColor: r.dark ? '#000' : '#fff' }} />)}
        </View>
      ))}
    </View>
  );
}
