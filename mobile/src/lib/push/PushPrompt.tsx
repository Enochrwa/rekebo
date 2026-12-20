import { Linking } from 'react-native';
import { useI18n } from '../i18n';
import { Button, Card, Heading, Muted } from '@/ui';
import { usePush } from './PushProvider';

/** Shown only after the person has something worth hearing about (an open request), never at launch. */
export function PushPromptCard() {
  const { t } = useI18n();
  const push = usePush();
  if (!push.canPrompt) return null;
  return (
    <Card testID="push-prompt">
      <Heading>{t('pushNotif.rationaleTitle')}</Heading>
      <Muted>{t('pushNotif.rationaleBody')}</Muted>
      <Button title={t('pushNotif.allow')} onPress={() => void push.enable()} testID="push-allow" />
      <Button variant="secondary" title={t('pushNotif.later')} onPress={() => void push.dismiss()} testID="push-later" />
    </Card>
  );
}

/** Account → "This phone". */
export function PushSection() {
  const { t } = useI18n();
  const push = usePush();
  return (
    <Card testID="push-section">
      <Heading>{t('pushNotif.section')}</Heading>
      <Muted>{push.permission === 'granted' ? t('pushNotif.on') : push.permission === 'denied' ? t('pushNotif.denied') : t('pushNotif.off')}</Muted>
      {push.permission === 'undetermined' ? <Button title={t('pushNotif.turnOn')} onPress={() => void push.enable()} testID="push-turn-on" /> : null}
      {push.permission !== 'undetermined' ? <Button variant="secondary" title={t('pushNotif.openSettings')} onPress={() => void Linking.openSettings()} testID="push-settings" /> : null}
    </Card>
  );
}
