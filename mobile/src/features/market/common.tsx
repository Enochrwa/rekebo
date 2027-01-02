import type { components } from '@rekebo/api-client';
import { CHECK_VALUES, type CheckName, type DeviceChecks } from '@rekebo/validators';
import { Text, View } from 'react-native';
import { type T } from '@/features/devices/model';
import { useI18n } from '@/lib/i18n';
import { Chip, Muted, SwitchRow, TruthLabel, useTheme, mendedCard } from '@/ui';

export type Listing = components['schemas']['ListingOut'];
export type ShopListing = components['schemas']['ShopListingOut'];

export const CHECK_NAMES = Object.keys(CHECK_VALUES) as CheckName[];

/** Seller's word and inspection result side by side; never merged into one grade. */
export function GradePair({ listing }: { listing: Pick<Listing, 'declared' | 'inspected'> }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const cell = (heading: string, grade: string | null, kind: 'reported' | 'inspected') => (
    <View style={{ flex: 1, gap: 4, padding: 12, borderWidth: 1, borderColor: th.border, ...mendedCard }}>
      <Muted>{heading}</Muted>
      {grade ? (
        <>
          <Text accessibilityLabel={tt('market.gradeN', { grade: grade.toUpperCase() })} style={{ color: th.text, fontSize: 30, fontWeight: '700' }}>{grade.toUpperCase()}</Text>
          <Text style={{ color: th.text }}>{tt(`market.grade.${grade}`)}</Text>
          <TruthLabel kind={kind} label={tt(`truth.${kind}`)} />
        </>
      ) : (
        <Muted>{tt('market.notInspected')}</Muted>
      )}
    </View>
  );
  return (
    <View style={{ flexDirection: 'row', gap: 8 }}>
      {cell(tt('market.sellerSays'), listing.declared.grade, 'reported')}
      {cell(tt('market.inspection'), listing.inspected?.grade ?? null, 'inspected')}
    </View>
  );
}

export function ChecksList({ listing }: { listing: Listing }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const text = (name: CheckName | 'powers_on', c: DeviceChecks) =>
    tt(`market.value.${name === 'powers_on' ? (c.powers_on ? 'yes' : 'no') : c[name]}`);
  const found = listing.inspected?.checks as DeviceChecks | undefined;
  return (
    <View style={{ gap: 8 }}>
      {(['powers_on', ...CHECK_NAMES] as const).map((name) => (
        <View key={name}>
          <Muted>{tt(`market.checks.${name}`)}</Muted>
          <Text style={{ color: th.text }}>{`${tt('market.sellerSays')}: ${text(name, listing.declared.checks as DeviceChecks)}`}</Text>
          {found ? <Text style={{ color: th.text, fontWeight: '600' }}>{`${tt('market.inspection')}: ${text(name, found)}`}</Text> : null}
        </View>
      ))}
    </View>
  );
}

export function ChecksFields({ value, onChange }: { value: DeviceChecks; onChange: (v: DeviceChecks) => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  return (
    <View style={{ gap: 8 }}>
      <SwitchRow label={tt('market.checks.powers_on')} value={value.powers_on} onValueChange={(powers_on) => onChange({ ...value, powers_on })} />
      {CHECK_NAMES.map((name) => (
        <View key={name} style={{ gap: 4 }} accessibilityRole="radiogroup">
          <Muted>{tt(`market.checks.${name}`)}</Muted>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {CHECK_VALUES[name].map((v) => (
              <Chip key={v} label={tt(`market.value.${v}`)} selected={value[name] === v} testID={`${name}-${v}`} onPress={() => onChange({ ...value, [name]: v } as DeviceChecks)} />
            ))}
          </View>
        </View>
      ))}
    </View>
  );
}
