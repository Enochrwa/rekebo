import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end journeys against the real API, database and production web build.
 * Needs Postgres with the roles from `infra/scripts/db-setup-test.sh`; see README "End-to-end".
 */
const API_PORT = 8000;
const WEB_PORT = 3000;
export const API = `http://localhost:${API_PORT}`;
const db = (role: string) => `postgresql+asyncpg://${role}:rekebo_dev_only@localhost:5432/rekebo_test`;

export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  expect: { timeout: 20_000 },
  forbidOnly: !!process.env['CI'],
  retries: 0,
  workers: 1,
  reporter: process.env['CI'] ? [['list'], ['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: `http://localhost:${WEB_PORT}`, locale: 'en-US', trace: 'retain-on-failure', ...devices['Pixel 7'] },
  webServer: [
    {
      command: `uv run alembic upgrade head && uv run uvicorn app.main:app --port ${API_PORT}`,
      cwd: process.env['E2E_BACKEND_DIR'] ?? '../backend',
      url: `${API}/v1/meta/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        APP_ENV: 'local',
        DATABASE_URL: process.env['E2E_DATABASE_URL'] ?? db('rekebo_app'),
        MIGRATOR_DATABASE_URL: process.env['E2E_MIGRATOR_DATABASE_URL'] ?? db('rekebo_migrator'),
        OTP_CHANNEL: 'console',
        OTP_DEV_FIXED_CODE: '123456',
        OTP_IP_LIMIT: '1000',
        // A browser suite calls far faster than a person.
        RATE_LIMIT_ENABLED: 'false',
        SAUTI_ENABLED: 'true',
        ASR_PROVIDER: 'sandbox',
        // Every run adds shops: notify all of them so this run's three are always included.
        REQUEST_FANOUT_SIZE: '500',
        JOBS_BACKEND: 'inline',
        JOBS_INLINE_IN_API: 'true',
        CORS_ALLOW_ORIGINS: `["http://localhost:${WEB_PORT}"]`,
      },
    },
    {
      command: `pnpm build && pnpm start --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_URL: API },
    },
  ],
});
