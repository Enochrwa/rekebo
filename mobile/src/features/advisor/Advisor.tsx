import type { components } from '@rekebo/api-client';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, ErrorBanner, Muted, TextField, useTheme } from '@/ui';

type Advice = components['schemas']['AdviceOut'];
const CONDITIONS = ['works_well', 'some_faults', 'many_faults'] as const;
export const whole = (v: string) => Number(v.replace(/\D/g, ''));

/** Repair or replace: the person's own figures, plus what Rekebo knows about their device. */
export function Advisor({ deviceId, repairCost }: { deviceId?: string; repairCost?: number }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const [repair, setRepair] = useState(repairCost ? String(repairCost) : '');
  const [replacement, setReplacement] = useState('');
  const [age, setAge] = useState('');
  const [condition, setCondition] = useState<(typeof CONDITIONS)[number] | ''>('');
  const run = useMutation({
    mutationFn: () =>
      call(auth.client.POST('/v1/advisor/repair-or-replace', {
        body: {
          repair_cost: whole(repair),
          replacement_cost: whole(replacement),
          ...(age.trim() ? { age_months: whole(age) } : {}),
          ...(condition ? { condition } : {}),
          ...(deviceId ? { device_id: deviceId } : {}),
        },
      })),
  });
  return (
    <View style={{ gap: 10 }}>
      <Muted>{t('advisor.intro')}</Muted>
      <TextField label={t('advisor.repairCost')} value={repair} onChangeText={setRepair} keyboardType="number-pad" maxLength={11} testID="advice-repair" />
      <TextField label={t('advisor.replacementCost')} value={replacement} onChangeText={setReplacement} keyboardType="number-pad" maxLength={11} testID="advice-replacement" />
      <TextField label={t('advisor.age')} value={age} onChangeText={setAge} keyboardType="number-pad" maxLength={3} testID="advice-age" />
      <Muted>{t('advisor.condition')}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {CONDITIONS.map((c) => <Chip key={c} label={tt(`advisor.conditions.${c}`)} selected={condition === c} onPress={() => setCondition(condition === c ? '' : c)} testID={`condition-${c}`} />)}
      </View>
      <Button title={t('advisor.run')} disabled={!(whole(repair) > 0 && whole(replacement) > 0)} loading={run.isPending} onPress={() => run.mutate()} testID="advice-run" />
      {run.error ? <ErrorBanner error={run.error} /> : null}
      {run.data ? <Result advice={run.data} /> : null}
    </View>
  );
}

function Result({ advice }: { advice: Advice }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  return (
    <Card testID="advice-result">
      <View style={{ gap: 6 }}>
        {advice.safety.includes('battery_swollen') ? <Banner kind="error">{t('advisor.battery')}</Banner> : null}
        <Text accessibilityRole="header" style={{ color: th.text, fontSize: 18, fontWeight: '800' }}>{tt(`advisor.verdict.${advice.verdict}`)}</Text>
        <Text style={{ color: th.text }}>{tt('advisor.percent', { percent: advice.cost_percent })}</Text>
        <Text style={{ color: th.text }}>{advice.saving >= 0 ? tt('advisor.saving', { amount: money(advice.saving) }) : tt('advisor.extra', { amount: money(-advice.saving) })}</Text>
        {advice.reasons.map((r) => <Text key={r.code} style={{ color: th.text }}>{`• ${tt(`advisor.reason.${r.code}`)}`}</Text>)}
        {advice.verdict !== 'repair' ? <Text style={{ color: th.text }}>{t('advisor.backup')}</Text> : null}
        <Muted>{tt(`advisor.confidence.${advice.confidence}`)}</Muted>
      </View>
    </Card>
  );
}
