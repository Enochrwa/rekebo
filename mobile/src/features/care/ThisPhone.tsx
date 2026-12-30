import * as Device from 'expo-device';
import { Screen, useFleet } from '@/features/fleet/common';
import { Card, Muted } from '@/ui';

const gigabytes = (bytes: number | null) => (bytes ? `${(bytes / 1024 ** 3).toFixed(1)} GB` : null);

/** S24 companion spike (ADR-0045): read on the phone, shown on the phone, sent nowhere. */
export function ThisPhoneScreen() {
  const { t } = useFleet();
  const rows: [string, string | null][] = [
    ['brand', Device.brand],
    ['model', Device.modelName],
    ['os', [Device.osName, Device.osVersion].filter(Boolean).join(' ') || null],
    ['memory', gigabytes(Device.totalMemory)],
    ['year', Device.deviceYearClass ? String(Device.deviceYearClass) : null],
  ];
  return (
    <Screen>
      <Muted>{t('companion.intro')}</Muted>
      <Card testID="this-phone">
        {rows.map(([key, value]) => (
          <Muted key={key}>{`${t(`companion.${key}`)}: ${value ?? t('companion.unknown')}`}</Muted>
        ))}
      </Card>
      <Muted>{t('companion.limits')}</Muted>
    </Screen>
  );
}
