/** Static settings live in app.json. Only values that differ per build come from the environment,
 * so a plain `expo start` works with none of them set. */
module.exports = ({ config }) => ({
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
