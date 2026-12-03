import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { messageFor, unwrap } from '@rekebo/api-client';
import type { Locale } from '@rekebo/i18n';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, TextField, useTheme } from '@/ui';

const LANGS: Locale[] = ['rw', 'en', 'fr'];

export function ProfileSection() {
  const { t, locale, setLocale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const { user } = useAuthState();
  const [name, setName] = useState(user?.display_name ?? '');
  const [lang, setLang] = useState<Locale>((user?.lang as Locale | undefined) ?? locale);
  const [status, setStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [errorKey, setErrorKey] = useState('errors.generic');

  async function save() {
    setStatus('saving');
    try {
      const me = unwrap(await auth.client.PATCH('/v1/me', { body: { display_name: name.trim() || null, lang } }));
      auth.setUser(me);
      setLocale(lang);
      setStatus('saved');
    } catch (e) {
      setErrorKey(messageFor(e).key);
      setStatus('error');
    }
  }

  return (
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={{ fontSize: 18, fontWeight: '600', color: th.text }}>{t('account.profileTitle')}</Text>
      <Text style={{ color: th.textMuted }}>{t('account.phone')}: {user?.identifiers[0]?.masked}</Text>
      <TextField label={t('account.displayName')} placeholder={t('account.displayNamePlaceholder')} maxLength={80} value={name} onChangeText={setName} autoComplete="name" />
      <Text style={{ color: th.text, fontSize: 14, fontWeight: '500' }}>{t('account.language')}</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        {LANGS.map((l) => (
          <Pressable key={l} accessibilityRole="radio" accessibilityState={{ selected: lang === l }} accessibilityLabel={t(`account.languages.${l}`)} onPress={() => setLang(l)}
            style={{ flex: 1, minHeight: th.touchTarget, borderWidth: 1, borderRadius: 10, alignItems: 'center', justifyContent: 'center', borderColor: lang === l ? th.primary : th.border, backgroundColor: lang === l ? th.card : 'transparent' }}>
            <Text style={{ color: th.text }}>{t(`account.languages.${l}`)}</Text>
          </Pressable>
        ))}
      </View>
      {status === 'error' ? <Banner kind="error">{t(errorKey)}</Banner> : null}
      {status === 'saved' ? <Banner kind="success">{t('account.saved')}</Banner> : null}
      <Button title={t('account.save')} loading={status === 'saving'} onPress={() => void save()} />
    </View>
  );
}
