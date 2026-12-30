// Expo auto-configures pnpm workspaces; keep the default and only extend if needed (ADR-0001).
const { getDefaultConfig } = require('expo/metro-config');
const config = getDefaultConfig(__dirname);

// Untranslated Kinyarwanda entries only repeat English behind a marker: ship the slim file.
const resolve = config.resolver.resolveRequest;
config.resolver.resolveRequest = (context, moduleName, platform) => {
  let name = moduleName.endsWith('/messages/rw.json') ? moduleName.replace(/rw\.json$/, 'rw.slim.json') : moduleName;
  // zod's entry point re-exports its error texts in every language (about 300 KB of source). The app
  // only ever uses the English default: its own copy comes from @rekebo/i18n.
  if (name === '../locales/index.js' && /[\\/]zod[\\/]v4[\\/]/.test(context.originModulePath)) name = '../locales/en.js';
  return (resolve ?? context.resolveRequest)(context, name, platform);
};

module.exports = config;
