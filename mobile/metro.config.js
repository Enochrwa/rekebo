// Expo auto-configures pnpm workspaces; keep the default and only extend if needed (ADR-0001).
const { getDefaultConfig } = require('expo/metro-config');
module.exports = getDefaultConfig(__dirname);
