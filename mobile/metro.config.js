// Expo auto-configures pnpm workspaces; keep the default and only extend if needed (ADR-0001).
const { getDefaultConfig } = require('expo/metro-config');
const config = getDefaultConfig(__dirname);

// Untranslated Kinyarwanda entries only repeat English behind a marker: ship the slim file.
const resolve = config.resolver.resolveRequest;
config.resolver.resolveRequest = (context, moduleName, platform) => {
  const name = moduleName.endsWith('/messages/rw.json') ? moduleName.replace(/rw\.json$/, 'rw.slim.json') : moduleName;
  return (resolve ?? context.resolveRequest)(context, name, platform);
};

module.exports = config;
