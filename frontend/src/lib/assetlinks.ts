export const ANDROID_PACKAGE = 'com.rekebo.app';

/** SHA-256 certificate fingerprints, upper-case hex pairs separated by colons (the format Android expects). */
const FINGERPRINT = /^([0-9A-F]{2}:){31}[0-9A-F]{2}$/;

export function parseFingerprints(raw: string | undefined): string[] {
  return (raw ?? '')
    .split(',')
    .map((f) => f.trim().toUpperCase())
    .filter((f) => FINGERPRINT.test(f));
}

/** Digital Asset Links statement for Android App Links. Without fingerprints it states nothing: never a made-up one. */
export function assetLinks(raw: string | undefined = process.env.ANDROID_APP_SHA256_CERT_FINGERPRINTS) {
  const fingerprints = parseFingerprints(raw);
  if (fingerprints.length === 0) return [];
  return [
    {
      relation: ['delegate_permission/common.handle_all_urls'],
      target: { namespace: 'android_app', package_name: ANDROID_PACKAGE, sha256_cert_fingerprints: fingerprints },
    },
  ];
}
