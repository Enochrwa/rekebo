import { expect, test } from '@playwright/test';
import { API } from '../playwright.config';

/** S25-01 and S25-04: the page policy blocks nothing we need, and the microphone works. */

test.use({
  permissions: ['microphone'],
  launchOptions: {
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
    ...(process.env['E2E_CHROMIUM'] ? { executablePath: process.env['E2E_CHROMIUM'] } : {}),
  },
});

test('pages run under the CSP and a problem can be spoken', async ({ page, context }) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && /Content Security Policy/i.test(m.text()) && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));

  for (const path of ['/', '/find', '/login', '/pricing', '/devices']) {
    const response = await page.goto(path);
    expect(response?.headers()['content-security-policy'], path).toContain("'nonce-");
  }

  const web = { 'X-Client': 'web/1.0.0' };
  const phone = `+25078${String(Date.now()).slice(-7)}`;
  await context.request.post(`${API}/v1/auth/otp/request`, { data: { phone }, headers: web });
  const signedIn = await context.request.post(`${API}/v1/auth/otp/verify`, {
    headers: web,
    data: { phone, code: '123456', age_confirmed: true, consents: [{ purpose: 'terms', version: 1 }, { purpose: 'privacy', version: 1 }] },
  });
  expect(signedIn.ok(), await signedIn.text()).toBe(true);

  await page.goto('/request');
  const panel = page.locator('section[aria-labelledby="voice-h"]');
  await panel.getByRole('button', { name: 'Allow and continue' }).click();
  await panel.getByRole('button', { name: 'Start recording' }).click();
  await page.waitForTimeout(1500);
  await panel.getByRole('button').first().click();
  await expect(panel.getByText(/We heard/)).toBeVisible();
  expect(errors).toEqual([]);
});
