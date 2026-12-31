import { warrantyUrl } from '@/features/tickets/model';

// eslint-disable-next-line @typescript-eslint/no-require-imports -- a CommonJS config file
const config = require('../app.config.js') as (input: { config: object }) => { android: object };
const saved = { ...process.env };
afterEach(() => {
  process.env = { ...saved };
});

const build = (env: Record<string, string>) => {
  process.env = { ...saved, ...env };
  return () => config({ config: {} });
};

it('leaves local development alone', () => {
  expect(build({})()).toHaveProperty('android');
});

it('refuses a store build without an https API address', () => {
  expect(build({ EAS_BUILD_PROFILE: 'production' })).toThrow('EXPO_PUBLIC_API_URL');
  expect(build({ EAS_BUILD_PROFILE: 'production', EXPO_PUBLIC_API_URL: 'http://10.0.2.2:8000' })).toThrow();
  expect(build({ EAS_BUILD_PROFILE: 'production', EXPO_PUBLIC_API_URL: 'https://api.rekebo.com' })()).toHaveProperty('android');
});

it('never builds a shared link from the API address', () => {
  process.env = { ...saved, EXPO_PUBLIC_API_URL: 'https://api.rekebo.com' };
  delete process.env.EXPO_PUBLIC_WEB_URL;
  expect(warrantyUrl('AB 1')).toBe('https://rekebo.com/w/AB%201');
});
