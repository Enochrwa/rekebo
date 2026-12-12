import { CameraView, useCameraPermissions } from 'expo-camera';
import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { ScrollView, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { extractQrCode, isValidQrCode, normaliseQrCode } from '@/lib/qr';
import { Banner, Button, ErrorBanner, Muted, TextField, useTheme } from '@/ui';

export function QrScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [badFormat, setBadFormat] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [perm, requestPerm] = useCameraPermissions();
  const handled = useRef(false);

  async function resolve(raw: string) {
    const normalised = normaliseQrCode(raw);
    if (!isValidQrCode(normalised)) {
      setBadFormat(true);
      return;
    }
    setBadFormat(false);
    setError(null);
    setBusy(true);
    try {
      const out = await call(auth.client.GET('/v1/public/qr/{code}', { params: { path: { code: normalised } } }));
      push(router, `/s/${out.slug}`);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      handled.current = false;
    }
  }

  async function startScan() {
    const p = perm?.granted ? perm : await requestPerm();
    if (p?.granted) {
      handled.current = false;
      setScanning(true);
    }
  }

  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14 }} keyboardShouldPersistTaps="handled">
      <Muted>{t('mobile.qr.intro')}</Muted>
      <TextField
        label={t('mobile.qr.codeLabel')}
        hint={t('mobile.qr.codeHint')}
        value={code}
        onChangeText={(v) => { setCode(v); setBadFormat(false); }}
        autoCapitalize="characters"
        autoCorrect={false}
        maxLength={12}
        error={badFormat ? t('mobile.qr.badFormat') : null}
      />
      <Button title={t('mobile.qr.open')} loading={busy} onPress={() => void resolve(code)} testID="qr-open" />
      {error ? <ErrorBanner error={error} /> : null}
      {perm && !perm.granted && perm.canAskAgain === false ? <Banner>{t('mobile.qr.cameraDenied')}</Banner> : null}
      {scanning ? (
        <View style={{ height: 320, borderRadius: 16, overflow: 'hidden' }}>
          <CameraView
            style={{ flex: 1 }}
            barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
            onBarcodeScanned={(r) => {
              if (handled.current) return;
              const found = extractQrCode(r.data);
              if (!found) return;
              handled.current = true;
              setScanning(false);
              setCode(found);
              void resolve(found);
            }}
          />
        </View>
      ) : null}
      <Button variant="secondary" title={scanning ? t('mobile.qr.stopScan') : t('mobile.qr.scan')} onPress={() => (scanning ? setScanning(false) : void startScan())} testID="qr-scan" />
    </ScrollView>
  );
}
