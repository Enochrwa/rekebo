/** Static settings live in app.json. Only values that differ per build come from the environment,
 * so a plain `expo start` works with none of them set. */
/** A store build without a real API address would talk to the Android emulator's host. EAS sets
 * EAS_BUILD_PROFILE on the build worker only, so local development is never affected. */
function checkReleaseEnv(env) {
  if (env.EAS_BUILD_PROFILE !== 'production') return;
  if (!/^https:\/\//.test(env.EXPO_PUBLIC_API_URL || '')) {
    throw new Error('Set EXPO_PUBLIC_API_URL to the https API address in the EAS "production" environment.');
  }
  if (env.EXPO_PUBLIC_WEB_URL && !/^https:\/\//.test(env.EXPO_PUBLIC_WEB_URL)) {
    throw new Error('EXPO_PUBLIC_WEB_URL must be an https address.');
  }
}

module.exports = ({ config }) => checkReleaseEnv(process.env) || ({
  ...config,
  android: {
    ...config.android,
    // FCM credentials: an EAS "file" secret exposed as GOOGLE_SERVICES_JSON (see README).
    ...(process.env.GOOGLE_SERVICES_JSON ? { googleServicesFile: process.env.GOOGLE_SERVICES_JSON } : {}),
  },
  extra: {
    ...config.extra,
    eas: { ...(config.extra && config.extra.eas), ...(process.env.EAS_PROJECT_ID ? { projectId: process.env.EAS_PROJECT_ID } : {}) },
  },
});
